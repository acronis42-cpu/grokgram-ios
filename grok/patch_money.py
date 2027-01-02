# -*- coding: utf-8 -*-
"""GrokGram iOS: раздел "Деньги" с балансом и историей с вашего сервера.
В папке репозитория grokgram-ios:  python add_money.py   (подключает патч к сборке)
Во время сборки:                    python grok/patch_money.py <папка исходников>
"""
import io, os, shutil, sys

def install():
    flow = ".github/workflows/build.yml"
    if not (os.path.isfile(flow) and os.path.isfile("grok/rebrand.py")):
        sys.exit("Запустите из папки grokgram-ios. Ничего не изменено.")
    with io.open(flow, "r", encoding="utf-8", newline="") as f:
        text = f.read()
    if "grok/patch_money.py" not in text:
        line = "/tmp/venv/bin/python grok/rebrand.py /Users/Shared/telegram-ios"
        if text.count(line) != 1:
            sys.exit("Не совпал build.yml. Ничего не изменено, пришлите мне это сообщение.")
        eol = "\r\n" if "\r\n" in text else "\n"
        text = text.replace(line, line + eol + "          " + line.replace("rebrand.py", "patch_money.py"))
        with io.open(flow, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    shutil.copyfile(os.path.abspath(__file__), "grok/patch_money.py")
    print("Готово: патч подключён к сборке. Теперь git add, commit, push.")

if len(sys.argv) < 2:
    install()
    sys.exit(0)
os.chdir(sys.argv[1])

BOT_URL = "https://t.me/GrokGramRoBot"
BASE = "submodules/TelegramUI/Components/"
SETTINGS = BASE + "PeerInfo/PeerInfoScreen/Sources/PeerInfoSettingsItems.swift"
SCREEN = BASE + "Stars/StarsTransactionsScreen/Sources/StarsTransactionsScreen.swift"

def read(path):
    if not os.path.isfile(path):
        sys.exit("Нет файла " + path + "\nНичего не изменено.")
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        raw = f.read()
    return raw.replace("\r\n", "\n"), "\r\n" in raw

def replace(text, old, new, name):
    if text.count(old) != 1:
        sys.exit("Не совпал код: %s. Ничего не изменено, пришлите мне это сообщение." % name)
    return text.replace(old, new)

def cut(text, start, end, new, name):
    """Заменяет всё от start (включительно) до end (не включая)."""
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        sys.exit("Не совпал код: %s. Ничего не изменено, пришлите мне это сообщение." % name)
    return text[:text.index(start)] + new + text[text.index(end):]

settings, settings_crlf = read(SETTINGS)
screen, screen_crlf = read(SCREEN)
if "GrokGram money" in settings or "GrokGram money" in screen:
    sys.exit("Патч уже применён.")

# 1. Настройки: пункт "Деньги" виден всегда, даже при нуле
settings = cut(settings,
    "    if let tonState = data.tonState {\n",
    "    if !isPremiumDisabled || context.isPremium {\n        items[.payment]!.append(PeerInfoScreenDisclosureItem(id: 104,",
    """    if let tonState = data.tonState {
        // GrokGram money
        let formattedLabel = formatTonAmountText(tonState.balance.value, dateTimeFormat: presentationData.dateTimeFormat)
        let smallLabelFont = Font.regular(floor(presentationData.listsFontSize.itemListBaseFontSize / 17.0 * 13.0))
        let labelFont = Font.regular(presentationData.listsFontSize.itemListBaseFontSize)
        let labelColor = presentationData.theme.list.itemSecondaryTextColor
        let balanceText = tonAmountAttributedString(formattedLabel, integralFont: labelFont, fractionalFont: smallLabelFont, color: labelColor, decimalSeparator: presentationData.dateTimeFormat.decimalSeparator)
        let moneyTitle = presentationData.strings.baseLanguageCode.hasPrefix("ru") ? "Деньги" : "Money"
        items[.payment]!.append(PeerInfoScreenDisclosureItem(id: 103, label: .attributedText(balanceText), text: moneyTitle, icon: PresentationResourcesSettings.gramEarnings, action: {
            interaction.openSettings(.ton)
        }))
    }
""", "пункт настроек")

# 2. Заголовок и описание экрана
screen = replace(screen,
    """                titleString = environment.strings.Stars_Ton_Title
                descriptionString = environment.strings.Stars_Ton_Description
""",
    """                // GrokGram money
                let isRussian = environment.strings.baseLanguageCode.hasPrefix("ru")
                titleString = isRussian ? "Деньги" : "Money"
                descriptionString = isRussian ? "Граммы GrokGram. Пополняются через бота в Telegram." : "GrokGram grams. Top up with our Telegram bot."
""", "заголовок")

# 3. Убираем блок "доходы с рекламы" и вывод
screen = replace(screen,
    "            let tonWithdrawAvailable = (self.revenueState?.balances.availableBalance.amount ?? StarsAmount.zero) > StarsAmount.zero\n",
    "", "переменная вывода")
screen = cut(screen,
    "            if component.starsContext.ton {\n                let proceedsSize = self.proceedsView.update(",
    "            let premiumConfiguration = PremiumConfiguration.with(appConfiguration: component.context.currentAppConfiguration.with { $0 })\n            let balanceSize",
    "", "блок доходов")

# 4. Кнопка "Пополнить" открывает бота в настоящем Telegram
screen = replace(screen,
    "actionTitle: component.starsContext.ton ? environment.strings.Ton_Withdraw : (",
    "actionTitle: component.starsContext.ton ? (environment.strings.baseLanguageCode.hasPrefix(\"ru\") ? \"Пополнить\" : \"Top Up\") : (",
    "название кнопки")
screen = replace(screen,
    " && (!component.starsContext.ton || tonWithdrawAvailable),\n",
    " || component.starsContext.ton,\n", "доступность кнопки")
screen = replace(screen,
    """                                if component.starsContext.ton {
                                    component.withdraw()
                                } else {
""",
    """                                if component.starsContext.ton {
                                    component.context.sharedContext.applicationBindings.openUrl("%s")
                                } else {
""" % BOT_URL, "действие кнопки")

# 5. При открытии экрана баланс граммов всегда запрашивается заново
screen = replace(screen,
    "        self.starsContext.load(force: false)\n        self.subscriptionsContext?.loadMore()\n",
    "        self.starsContext.load(force: self.starsContext.ton)\n        self.subscriptionsContext?.loadMore()\n",
    "обновление баланса")

# Пишем только после того, как совпало всё
for path, text, crlf in ((SETTINGS, settings, settings_crlf), (SCREEN, screen, screen_crlf)):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace("\n", "\r\n") if crlf else text)
    print("изменён:", path)
print("money patch OK")
