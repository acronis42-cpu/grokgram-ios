#!/usr/bin/env python3
"""Turn an owpengram-ios checkout (tag O11) into GrokGram. Usage: rebrand.py <source dir>"""
import json, pathlib, re, shutil, sys, urllib.request
from PIL import Image, ImageChops

here = pathlib.Path(__file__).resolve().parent
src = pathlib.Path(sys.argv[1])
cfg = json.loads((here / "config.json").read_text(encoding="utf-8"))
name, host, port = cfg["name"], cfg["host"].strip(), int(cfg["port"])
if not host or host.startswith("PUT_"):
    sys.exit("grok/config.json: set your server address in 'host'")

key = cfg.get("rsa_public_key", "").strip()
if not key:
    url = f"http://{host}:{port}/owpengram/server-info"
    try:
        key = json.load(urllib.request.urlopen(url, timeout=20))["rsa_public_key_pem"].strip()
    except Exception as e:
        sys.exit(f"Cannot get RSA key from {url}: {e}. Put the PUBLIC key into rsa_public_key.")
if "PUBLIC KEY" not in key or "PRIVATE" in key:
    sys.exit("rsa_public_key must be a PUBLIC key")

def sub(path, pattern, repl, count=1):
    p = src / path
    text, n = re.subn(pattern, lambda m: repl, p.read_text(encoding="utf-8"), count=count, flags=re.S)
    if not n:
        sys.exit(f"{path}: pattern not found: {pattern}")
    p.write_text(text, encoding="utf-8")

servers = "submodules/TelegramCore/Sources/Owpengram/OwpengramServers.swift"
sub(servers, r'static let defaultHost = "[^"]*"', f"static let defaultHost = {json.dumps(host)}")
sub(servers, r"static let defaultPort: Int32 = \d+", f"static let defaultPort: Int32 = {port}")
sub(servers, r'static let owpengramRsaPublicKey = .*?-----END RSA PUBLIC KEY-----[^"]*"',
    f"static let owpengramRsaPublicKey = {json.dumps(key)}")
sub(servers, r"return \[owpengram, telegram\] \+ customServers\(rootPath: rootPath\)", "return [owpengram]")
sub(servers, r"The public OwpenGram server\.", f"{name} server.")
sub(servers, r'name: "OwpenGram"', f'name: "{name}"')

sub(servers, r'mainDcId: 1', 'mainDcId: 2')
sub('build-system/bazel-rules/rules_apple/tools/plisttool/plisttool.py', 'expire = self._profile_metadata.get..ExpirationDate..', 'expire = None')
# no server screen: every login record is bound to our server from the start
sub(servers, r"public static func server\(accountBasePath basePath: String\) -> OwpengramServer\? \{",
    "public static func server(accountBasePath basePath: String) -> OwpengramServer? {\n        if basePath.count >= 0 { return OwpengramServers.owpengram }")
sub(servers, r"public static func hasBinding\(accountBasePath basePath: String\) -> Bool \{",
    "public static func hasBinding(accountBasePath basePath: String) -> Bool {\n        if basePath.count >= 0 { return true }")
auth = "submodules/AuthorizationUI/Sources/AuthorizationSequenceController.swift"
# show the welcome screen first, like Telegram
sub(auth, r"else if self\.otherAccountPhoneNumbers\.1\.isEmpty && self\.owpengramHasServer \{",
    "else if self.otherAccountPhoneNumbers.1.isEmpty && !self.owpengramHasServer {")
# Back from phone entry returns to the welcome screen
sub(auth, r"self\.owpengramReopenServerPicker = true\n", "self.owpengramReopenServerPicker = false\n")

# no "new OwpenGram release" prompts
sub("submodules/TelegramCore/Sources/Owpengram/OwpengramUpdates.swift",
    r'latestReleaseApiUrl = "[^"]*"', 'latestReleaseApiUrl = "http://127.0.0.1:9/"')

# visible name: Info.plist strings and translations (code identifiers are spelled "Owpengram")
sub("Telegram/BUILD", "OwpenGram", name, count=0)
for f in (src / "Telegram/Telegram-iOS").glob("*.lproj/*.strings"):
    raw = f.read_bytes()
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    f.write_bytes(raw.decode(enc).replace("OwpenGram", name).encode(enc))

# same as the official O11 IPA: no app extensions
sub("Telegram/BUILD", r"extensions = select\(\{.*?\}\),\n(?=\s*# Embed)", "extensions = [],\n")

# icon: white letter on a blue fill
icon = src / "Telegram/Telegram-iOS/Telegram.icon"
im = Image.open(here / "icon.png").convert("RGBA").resize((1024, 1024), Image.LANCZOS)
r, _, _, a = im.split()
glyph = Image.new("RGBA", im.size, (255, 255, 255, 0))
glyph.putalpha(ImageChops.multiply(r, a))
shutil.rmtree(icon / "Assets")
(icon / "Assets").mkdir()
glyph.save(icon / "Assets/glyph.png")
(icon / "icon.json").write_text(json.dumps({
    "fill": {"solid": "srgb:0.00000,0.50588,1.00000,1.00000"},
    "groups": [{"layers": [{"glass": False, "image-name": "glyph.png", "name": "glyph"}],
                "shadow": {"kind": "neutral", "opacity": 0.3},
                "translucency": {"enabled": False, "value": 0.5}}],
    "supported-platforms": {"circles": ["watchOS"], "squares": "shared"}}, indent=2))
print("rebrand OK:", name, host, port)

# welcome screen, first page: our icon instead of the OwpenGram logo animation
import base64, io
logo = Image.open(here / "icon.png").convert("RGBA").resize((420, 420), Image.LANCZOS)
canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
canvas.paste(logo, (46, 46), logo)
buf = io.BytesIO()
canvas.save(buf, "PNG", optimize=True)
intro = "submodules/RMIntro/Sources/platform/ios/OwpgIntroIconView.m"
sub(intro, r"    TLottieAnimation \*animation = \[self animationForPage:_page\];\n",
    """    if (_page == 0) {
        static UIImage *grokLogo = nil;
        if (grokLogo == nil) {
            NSData *data = [[NSData alloc] initWithBase64EncodedString:@"%s" options:0];
            grokLogo = [UIImage imageWithData:data];
        }
        [CATransaction begin];
        [CATransaction setDisableActions:true];
        _contentLayer.contents = (__bridge id)grokLogo.CGImage;
        [CATransaction commit];
        return;
    }

    TLottieAnimation *animation = [self animationForPage:_page];
""" % base64.b64encode(buf.getvalue()).decode())
sub('build-system/appstore-configuration.json', '(?<=enable_siri.: )true', 'false')
sub('build-system/appstore-configuration.json', '(?<=enable_icloud.: )true', 'false')

# no "OwpenGram <version>" row in Settings
sub("submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoSettingsItems.swift",
    r'    let appVersion = \(Bundle\.main[^\n]*\n    let owpengramVersion = .*?owpengram-ios"\)\n    \}\)\)\n', "")
