"use strict";
/* Interfeys tillari: oʻzbekcha (lotin) va ruscha.
   Oʻzbek imlosi: oʻ, gʻ — U+02BB (ʻ); tutuq belgisi — U+02BC (ʼ). */
const I18N = {
  uz: {
    appName: "Chek oʻquvchi", appSub: "QR cheklar",
    navReceipts: "Cheklar", navReport: "Oylik hisobot", navSettings: "Sozlamalar",
    via: "ofd.soliq.uz orqali",
    title: "Cheklar", loading: "Yuklanmoqda…", month: "Oy", allMonths: "Barcha oylar",
    btnReestr: "Excel-reyestr", btn1c: "1C fayli (Didox)",
    scanPh: "USB skaner bilan chekni oʻqing yoki QR havolani qoʻying", scanReady: "Tayyor",
    btnCam: "Kamera", btnImg: "Rasm yuklash", btnManual: "Qoʻlda kiritish",
    kCount: "Cheklar", kTotal: "Jami (QQS bilan)", kNet: "QQSsiz summa", kVat: "QQS jami", som: "soʻm",
    listTitle: "Kiritilgan cheklar", newestFirst: "Avval yangilari",
    thDate: "Sana", thSeller: "Sotuvchi", thTotal: "Jami", thStatus: "Holat",
    emptyH: "Birinchi chekni kiriting", emptyP: "USB skaner bilan QR kodni oʻqing, chek rasmini yuklang yoki raqamlarini qoʻlda kiriting.",
    pickH: "Chekni tanlang", pickP: "Mahsulotlar va QQS shu yerda koʻrinadi.",
    subtitle: "{m} · {n} ta chek", pendingN: "{n} tasi kutilmoqda", checkN: "{n} tasini tekshiring",
    stPending: "Kutilmoqda", stNoVat: "QQSsiz", stNoVatTip: "Sotuvchi QQS toʻlovchisi emas — my.soliq.uz ga yuborilmaydi",
    stNoRrn: "RRN yoʻq", stCheck: "Tekshiring", stReady: "Tayyor",
    stSoliqReg: "Soliqda roʻyxatda", stSoliqDel: "Soliqda oʻchirilgan",
    waitingSoliq: "Soliqdan kutilmoqda", products: "{n} ta mahsulot", pick: "Tanlash",
    selected: "{n} ta tanlandi", bExcel: "Excel", b1c: "1C fayli", bSoliq: "my.soliq.uz ga yuborish", bRefresh: "Holatni yangilash", bCancel: "Bekor qilish",
    receiptNo: "Chek №{n}", notFormed: "Soliqda hali shakllanmagan", retry: "Qayta urinish", openSoliq: "Soliqda ochish", del: "Oʻchirish",
    gotIt: "Chek olindi",
    payment: "Toʻlov", card: "Bank kartasi", cash: "Naqd",
    thProduct: "Mahsulot", thQty: "Soni", thNet: "QQSsiz", thVat: "QQS", total: "Jami",
    unitTip: "Oʻlchov birligini oʻzgartirish", unitPrompt: "Oʻlchov birligi (masalan: литр, шт, кг). Boʻsh qoldirsangiz, soliqdagidek boʻladi:",
    checkH: "Tekshiring",
    noVatH: "QQSsiz chek", noVatP: "Sotuvchi QQS toʻlovchisi emas (QQS 0%), shuning uchun bu chek my.soliq.uz ga korporativ karta cheki sifatida yuborilmaydi. 1C fayli va reyestrga kiradi.",
    soliqRegH: "my.soliq.uz da roʻyxatga olingan", soliqDelH: "my.soliq.uz da oʻchirilgan", soliqDate: "Sana: {d}",
    soliqBoxH: "my.soliq.uz — korporativ karta cheki", rrnLabel: "RRN (bank cheki)", rrnPh: "12 xonali raqam", save: "Saqlash",
    fillForm: "Formani toʻldirish", notCard: "Karta bilan toʻlanmagan", checkSent: "Holatini tekshirish",
    note: "Izoh", addNote: "Izoh qoʻshish", notePrompt: "Izoh:",
    delConfirm: "Chekni oʻchirasizmi? Bu amalni qaytarib boʻlmaydi.",
    wait: "Kuting…", rrnSaved: "RRN saqlandi", attention: "Diqqat: ",
    batchH: "my.soliq.uz ga yuborish",
    batchP: "Dastur har bir chekni formaga kiritadi, summa va QQS ni saytdagi bilan solishtiradi, mos kelsa «Юбориш» ni bosadi va holatini roʻyxatdan oladi. RRN yoʻq cheklar uchun bank chekidagi 12 xonali RRN ni shu yerda yozing.",
    whyNotLoaded: "Soliqdan hali olinmagan", whySent: "Avval yuborilgan", whyNoVat: "QQSsiz chek — yuborilmaydi",
    rrnInPh: "RRN (12 raqam)", sendN: "{n} ta chekni yuborish",
    sending: "my.soliq.uz ga yuborilmoqda…", sendingN: "my.soliq.uz: {d}/{t}",
    doneAll: "Tayyor: {ok} ta chek soliqda roʻyxatga olindi", doneSome: "Tayyor: {ok} ta yuborildi, {bad} tasi yuborilmadi",
    refreshing: "Holatlar yangilanmoqda…", refreshed: "Holatlar yangilandi",
    loadingSoliq: "Soliqdan olinmoqda…", readingImgs: "{n} ta rasm oʻqilmoqda…",
    camH: "Kamera bilan skanerlash", camP: "QR kodni ramka ichiga keltiring. Bir nechta chekni ketma-ket skanerlash mumkin.",
    camRead: "Oʻqildi, soliqdan olinmoqda…", camNext: "Keyingi chekni koʻrsating.", camFail: "Kamera ochilmadi: ",
    manH: "Chekni qoʻlda kiritish", manP: "Raqamlar chekning pastki qismida yozilgan.",
    manTerm: "Fiskal modul (terminal) raqami", manNum: "Chek raqami", manSign: "Fiskal belgi", manDate: "Sana", manTime: "Vaqt",
    manGo: "Soliqdan olish", manErrTerm: "Fiskal modul raqami LG000000000001 koʻrinishida boʻlsin", manErrDate: "Sana 12.12.2026 koʻrinishida boʻlsin",
    close: "Yopish",
    repTitle: "Oylik hisobot", repSub: "Sotuvchi va mahsulot (MXIK) boʻyicha, QQS alohida", repXlsx: "Excelga yuklab olish",
    repSellers: "Sotuvchilar boʻyicha", repGoods: "Mahsulotlar boʻyicha", thStir: "STIR", thCount: "Cheklar", thMxik: "MXIK", thName: "Nomi", repEmpty: "Bu oyda chek yoʻq",
    setTitle: "Sozlamalar", setSub: "1C fayldagi «Покупатель» rekvizitlari, oʻlchov birligi, Telegram bot va til",
    setBuyer: "Xaridor (sizning korxonangiz)", setName: "Nomi", setInn: "INN (STIR)", setAddr: "Manzil", setVatCode: "QQS toʻlovchisi kodi", setAcc: "Hisob raqami (R/S)", setMfo: "MFO",
    setUnits: "Oʻlchov birligi", setFuel: "Benzin cheklarida soliqdagi «тонна» oʻrniga «литр» yozilsin (miqdor litrda boʻlgani uchun)",
    set1c: "1C fayllari", setAuto: "QQSli chek kiritilishi bilan 1C uchun Didox faylini papkaga avtomatik yozsin", setDir: "Papka",
    setBot: "Telegram bot", setBotP: "@BotFather orqali yangi bot oching va tokenini shu yerga kiriting. Telefonda chekning QR havolasini yoki rasmini botga yuborasiz — dastur uni oʻzi oladi.",
    setToken: "Bot tokeni", setTokenSet: "Token saqlangan (oʻzgartirish uchun yangisini yozing)", setStatus: "Holati:", setNoToken: "Token kiritilmagan",
    setAllowed: "Ruxsat berilganlar (Telegram ID)", setRequests: "Ruxsat soʻraganlar", setNobody: "Hali hech kim yoʻq. Token kiritilgach, botga birinchi yozgan odam uning egasi boʻladi.",
    setNoReq: "Soʻrov yoʻq", setRemove: "olib tashlash", setAllow: "ruxsat berish",
    setLan: "Telefondan ulanish (bitta Wi-Fi tarmogʻida)", setLanOn: "Telefondan ulanishga ruxsat berish", setPin: "PIN (telefonda soʻraladi: istalgan foydalanuvchi nomi va shu PIN)",
    setLanOpen: "Telefon brauzerida oching:", setNoLan: "Tarmoq manzili topilmadi", saved: "Saqlandi", pinErr: "Telefondan ulanish uchun kamida 4 xonali PIN kiriting",
    setLang: "Til", errPrefix: "Xato",
    loginH: "Tizimga kirish", loginUser: "Login", loginPass: "Parol", loginGo: "Kirish", loginNoAdmin: "Administrator hali yaratilmagan. Serverga QRCHEK_ADMIN_PASSWORD kiritilishi kerak.",
    logout: "Chiqish", byWhom: "Kiritgan: {n}",
    agentOn: "Kompyuter agenti ulangan", agentOff: "Kompyuter agenti ulanmagan", queueN: "navbatda: {n}",
    queued: "Navbatga qoʻyildi — kompyuterdagi dastur bajaradi", jobRunning: "my.soliq.uz bilan ishlanmoqda…",
    jobsDone: "Tayyor: {ok} ta bajarildi, {bad} tasi bajarilmadi", jobsDoneAll: "Tayyor: {ok} ta bajarildi",
    jobWait: "Kompyuter agenti hozir ulanmagan. Ishlar navbatda turadi va kompyuterdagi dastur yoqilganda bajariladi.",
    setUsers: "Foydalanuvchilar", uName: "Ism familiya", uLogin: "Login", uPass: "Parol", uPassNew: "Yangi parol (oʻzgartirmasangiz boʻsh qoldiring)",
    uRole: "Rol", uAdmin: "Administrator", uUser: "Xodim", uViewAll: "Hamma cheklarni koʻradi", uSend: "my.soliq.uz ga yuboradi", uTg: "Telegram ID", uActive: "Faol",
    uAdd: "Foydalanuvchi qoʻshish", uSave: "Saqlash", uEdit: "Tahrirlash", uOwnOnly: "Faqat oʻzinikini koʻradi",
    setAgent: "Kompyuter agenti (my.soliq.uz)", setAgentP: "ЭЦП kaliti turgan kompyuterdagi QR chek dasturi my.soliq.uz ishlarini bajaradi. Yangi token yarating va uni oʻsha kompyuterdagi dasturning Sozlamalar → Server boʻlimiga kiriting. Token faqat bir marta koʻrsatiladi.",
    agentNew: "Yangi token yaratish", agentNewConfirm: "Yangi token yaratilsa, eskisi bekor boʻladi. Davom etasizmi?", agentTokenShow: "Token (nusxalab oling, qayta koʻrsatilmaydi):",
    setServer: "Umumiy server", setServerP: "Kompyuterni Bayan ERP serveridagi umumiy bazaga ulang. Ulangandan keyin oyna server saytini ochadi, bu kompyuter esa my.soliq.uz ishlarini bajaradi.",
    srvUrl: "Server manzili", srvToken: "Agent tokeni", srvConnect: "Ulash", srvDisconnect: "Uzish", srvMigrate: "Cheklarni serverga koʻchirish",
    srvConnected: "Ulangan: {u}", srvNot: "Ulanmagan", srvMigrated: "Koʻchirildi: {a} ta yangi, {u} tasi yangilandi (jami {t})", srvOpen: "Server saytini ochish",
    tgAttach: "Foydalanuvchiga biriktiring: Foydalanuvchilar → Telegram ID",
  },
  ru: {
    appName: "Чтение чеков", appSub: "QR-чеки",
    navReceipts: "Чеки", navReport: "Отчёт за месяц", navSettings: "Настройки",
    via: "через ofd.soliq.uz",
    title: "Чеки", loading: "Загрузка…", month: "Месяц", allMonths: "Все месяцы",
    btnReestr: "Реестр Excel", btn1c: "Файл для 1С (Didox)",
    scanPh: "Отсканируйте чек USB-сканером или вставьте QR-ссылку", scanReady: "Готово",
    btnCam: "Камера", btnImg: "Загрузить фото", btnManual: "Ввести вручную",
    kCount: "Чеки", kTotal: "Итого (с НДС)", kNet: "Сумма без НДС", kVat: "Всего НДС", som: "сум",
    listTitle: "Введённые чеки", newestFirst: "Сначала новые",
    thDate: "Дата", thSeller: "Продавец", thTotal: "Сумма", thStatus: "Статус",
    emptyH: "Введите первый чек", emptyP: "Отсканируйте QR-код USB-сканером, загрузите фото чека или введите его реквизиты вручную.",
    pickH: "Выберите чек", pickP: "Здесь появятся товары и НДС.",
    subtitle: "{m} · чеков: {n}", pendingN: "ожидают: {n}", checkN: "проверить: {n}",
    stPending: "Ожидает", stNoVat: "Без НДС", stNoVatTip: "Продавец не плательщик НДС — в my.soliq.uz не отправляется",
    stNoRrn: "Нет RRN", stCheck: "Проверить", stReady: "Готов",
    stSoliqReg: "Зарегистрирован", stSoliqDel: "Удалён в налоговой",
    waitingSoliq: "Ожидается из налоговой", products: "товаров: {n}", pick: "Выбрать",
    selected: "Выбрано: {n}", bExcel: "Excel", b1c: "Файл 1С", bSoliq: "Отправить в my.soliq.uz", bRefresh: "Обновить статус", bCancel: "Отмена",
    receiptNo: "Чек №{n}", notFormed: "Чек ещё не сформирован в налоговой", retry: "Повторить", openSoliq: "Открыть в налоговой", del: "Удалить",
    gotIt: "Чек получен",
    payment: "Оплата", card: "Банковская карта", cash: "Наличные",
    thProduct: "Товар", thQty: "Кол-во", thNet: "Без НДС", thVat: "НДС", total: "Итого",
    unitTip: "Изменить единицу измерения", unitPrompt: "Единица измерения (например: литр, шт, кг). Оставьте пустым — будет как в налоговой:",
    checkH: "Проверьте",
    noVatH: "Чек без НДС", noVatP: "Продавец не является плательщиком НДС (НДС 0%), поэтому чек не отправляется в my.soliq.uz как чек корпоративной карты. В файл 1С и реестр он попадает.",
    soliqRegH: "Зарегистрирован в my.soliq.uz", soliqDelH: "Удалён в my.soliq.uz", soliqDate: "Дата: {d}",
    soliqBoxH: "my.soliq.uz — чек корпоративной карты", rrnLabel: "RRN (чек терминала)", rrnPh: "12 цифр", save: "Сохранить",
    fillForm: "Заполнить форму", notCard: "Оплачен не картой", checkSent: "Проверить статус",
    note: "Примечание", addNote: "Добавить примечание", notePrompt: "Примечание:",
    delConfirm: "Удалить чек? Это действие нельзя отменить.",
    wait: "Подождите…", rrnSaved: "RRN сохранён", attention: "Внимание: ",
    batchH: "Отправка в my.soliq.uz",
    batchP: "Программа вносит каждый чек в форму, сверяет сумму и НДС с данными сайта, при совпадении нажимает «Юбориш» и берёт статус из списка. Для чеков без RRN введите 12-значный RRN с чека терминала здесь.",
    whyNotLoaded: "Ещё не получен из налоговой", whySent: "Уже отправлен", whyNoVat: "Без НДС — не отправляется",
    rrnInPh: "RRN (12 цифр)", sendN: "Отправить чеков: {n}",
    sending: "Отправка в my.soliq.uz…", sendingN: "my.soliq.uz: {d}/{t}",
    doneAll: "Готово: зарегистрировано чеков — {ok}", doneSome: "Готово: отправлено — {ok}, не отправлено — {bad}",
    refreshing: "Обновление статусов…", refreshed: "Статусы обновлены",
    loadingSoliq: "Получение из налоговой…", readingImgs: "Распознаётся фото: {n}…",
    camH: "Сканирование камерой", camP: "Наведите рамку на QR-код. Можно сканировать несколько чеков подряд.",
    camRead: "Считано, получаем данные…", camNext: "Покажите следующий чек.", camFail: "Камера не открылась: ",
    manH: "Ввод чека вручную", manP: "Реквизиты напечатаны внизу чека.",
    manTerm: "Номер фискального модуля (терминала)", manNum: "Номер чека", manSign: "Фискальный признак", manDate: "Дата", manTime: "Время",
    manGo: "Получить из налоговой", manErrTerm: "Номер фискального модуля в формате LG000000000001", manErrDate: "Дата в формате 12.12.2026",
    close: "Закрыть",
    repTitle: "Отчёт за месяц", repSub: "По продавцам и товарам (ИКПУ), НДС отдельно", repXlsx: "Скачать в Excel",
    repSellers: "По продавцам", repGoods: "По товарам", thStir: "ИНН", thCount: "Чеков", thMxik: "ИКПУ", thName: "Наименование", repEmpty: "В этом месяце чеков нет",
    setTitle: "Настройки", setSub: "Реквизиты «Покупателя» для файла 1С, единицы измерения, Telegram-бот и язык",
    setBuyer: "Покупатель (ваша организация)", setName: "Наименование", setInn: "ИНН", setAddr: "Адрес", setVatCode: "Код плательщика НДС", setAcc: "Расчётный счёт", setMfo: "МФО",
    setUnits: "Единицы измерения", setFuel: "В чеках на бензин писать «литр» вместо «тонна» из налоговой (количество указано в литрах)",
    set1c: "Файлы для 1С", setAuto: "Автоматически сохранять файл Didox для 1С в папку при вводе чека с НДС", setDir: "Папка",
    setBot: "Telegram-бот", setBotP: "Создайте бота через @BotFather и вставьте его токен сюда. С телефона отправляйте боту QR-ссылку или фото чека — программа заберёт их сама.",
    setToken: "Токен бота", setTokenSet: "Токен сохранён (чтобы изменить, введите новый)", setStatus: "Статус:", setNoToken: "Токен не указан",
    setAllowed: "Разрешённые (Telegram ID)", setRequests: "Запросили доступ", setNobody: "Пока никого. После ввода токена первый написавший боту станет его владельцем.",
    setNoReq: "Запросов нет", setRemove: "убрать", setAllow: "разрешить",
    setLan: "Подключение с телефона (в одной сети Wi-Fi)", setLanOn: "Разрешить подключение с телефона", setPin: "PIN (запрашивается на телефоне: любое имя пользователя и этот PIN)",
    setLanOpen: "Откройте в браузере телефона:", setNoLan: "Сетевой адрес не найден", saved: "Сохранено", pinErr: "Для подключения с телефона укажите PIN не короче 4 цифр",
    setLang: "Язык", errPrefix: "Ошибка",
    loginH: "Вход в систему", loginUser: "Логин", loginPass: "Пароль", loginGo: "Войти", loginNoAdmin: "Администратор ещё не создан. На сервере нужно задать QRCHEK_ADMIN_PASSWORD.",
    logout: "Выйти", byWhom: "Ввёл: {n}",
    agentOn: "Агент на компьютере подключён", agentOff: "Агент на компьютере не подключён", queueN: "в очереди: {n}",
    queued: "Поставлено в очередь — выполнит программа на компьютере", jobRunning: "Работа с my.soliq.uz…",
    jobsDone: "Готово: выполнено — {ok}, не выполнено — {bad}", jobsDoneAll: "Готово: выполнено — {ok}",
    jobWait: "Агент на компьютере сейчас не подключён. Задания подождут в очереди и выполнятся, когда программа на компьютере будет запущена.",
    setUsers: "Пользователи", uName: "ФИО", uLogin: "Логин", uPass: "Пароль", uPassNew: "Новый пароль (оставьте пустым, чтобы не менять)",
    uRole: "Роль", uAdmin: "Администратор", uUser: "Сотрудник", uViewAll: "Видит все чеки", uSend: "Отправляет в my.soliq.uz", uTg: "Telegram ID", uActive: "Активен",
    uAdd: "Добавить пользователя", uSave: "Сохранить", uEdit: "Изменить", uOwnOnly: "Видит только свои",
    setAgent: "Агент на компьютере (my.soliq.uz)", setAgentP: "Задания my.soliq.uz выполняет программа QR чек на компьютере с ключом ЭЦП. Создайте новый токен и введите его в программе на том компьютере: Настройки → Сервер. Токен показывается только один раз.",
    agentNew: "Создать новый токен", agentNewConfirm: "При создании нового токена старый перестанет работать. Продолжить?", agentTokenShow: "Токен (скопируйте, повторно не показывается):",
    setServer: "Общий сервер", setServerP: "Подключите компьютер к общей базе на сервере Bayan ERP. После подключения окно открывает сайт сервера, а этот компьютер выполняет задания my.soliq.uz.",
    srvUrl: "Адрес сервера", srvToken: "Токен агента", srvConnect: "Подключить", srvDisconnect: "Отключить", srvMigrate: "Перенести чеки на сервер",
    srvConnected: "Подключено: {u}", srvNot: "Не подключено", srvMigrated: "Перенесено: новых — {a}, обновлено — {u} (всего {t})", srvOpen: "Открыть сайт сервера",
    tgAttach: "Привяжите к пользователю: Пользователи → Telegram ID",
  },
};

const MONTHS = {
  uz: ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"],
  ru: ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"],
};

/* Server (va bot) xabarlari oʻzbekcha keladi — rus tilida koʻrsatish uchun */
const SERVER_RU = [
  [/^Bu chek avval kiritilgan(.*)$/, "Этот чек уже введён$1"],
  [/^Bu soliq cheki QR kodi emas$/, "Это не QR-код налогового чека"],
  [/^QR havolada ma'lumot yetishmaydi: (.*)$/, "В QR-ссылке не хватает данных: $1"],
  [/^Chek soliqda hali shakllanmagan.*$/, "Чек ещё не сформирован в налоговой (это может занять до 48 часов). Попробуйте позже."],
  [/^Soliq sahifasi javob bermadi.*$/, "Сайт налоговой не ответил. Проверьте интернет и повторите."],
  [/^Soliq sahifasida chek topilmadi.*$/, "Чек не найден в налоговой. Проверьте QR или введённые реквизиты."],
  [/^Rasmda QR ham, chek raqamlari ham aniq o'qilmadi.*$/, "На фото не удалось прочитать ни QR, ни реквизиты чека. Сделайте фото чётче или введите вручную."],
  [/^Rasm o'qilmadi.*$/, "Не удалось открыть изображение (JPG, PNG или WEBP)."],
  [/^Bank cheki: RRN (\d+) → (.*)$/, "Чек терминала: RRN $1 → $2"],
  [/^Bank cheki saqlandi \(RRN (\d+)\).*$/, "Чек терминала сохранён (RRN $1). Он привяжется, когда будет введён фискальный чек."],
  [/^RRN 12 xonali raqam bo'lishi kerak$/, "RRN должен состоять из 12 цифр"],
  [/^Chek topilmadi$/, "Чек не найден"],
  [/^Chekda QQS yo'q$/, "В чеке нет НДС"],
  [/^Chek bank kartasi bilan to'lanmagan$/, "Чек оплачен не банковской картой"],
  [/^Fiskal belgi yo'q.*$/, "Нет фискального признака — введите чек через QR"],
  [/^Bu chek my.soliq.uz da allaqachon ro'yxatga olingan$/, "Этот чек уже зарегистрирован в my.soliq.uz"],
  [/^Forma to'ldirildi, lekin RRN yo'q.*$/, "Форма заполнена, но нет RRN — введите RRN в окне или загрузите фото чека терминала. Затем нажмите «Юбориш» и «Проверить статус»."],
  [/^Forma to'ldirildi\..*$/, "Форма заполнена. Проверьте в открывшемся окне, нажмите «Юбориш», затем «Проверить статус»."],
  [/^Soliqda ro'yxatga olingan$/, "Зарегистрирован в налоговой"],
  [/^Soliqda o'chirilgan$/, "Удалён в налоговой"],
  [/^Hali ro'yxatda ko'rinmayapti$/, "Пока не виден в списке"],
  [/^my.soliq.uz ga kirilmagan.*$/, "Вход в my.soliq.uz не выполнен. Войдите в открывшемся окне через «ЭРИ билан кириш» и повторите."],
  [/^Yuborildi — soliqda ro'yxatga olindi$/, "Отправлен — зарегистрирован в налоговой"],
  [/^Saytda allaqachon bor$/, "Уже есть на сайте"],
  [/^Avval yuborilgan$/, "Уже отправлен"],
  [/^RRN yo'q.*$/, "Нет RRN — загрузите фото чека терминала или введите RRN"],
  [/^Yuborilmadi: (.*)$/, "Не отправлен: $1"],
  [/^Jami summa: saytda (.*), chekda (.*)$/, "Сумма: на сайте $1, в чеке $2"],
  [/^Eksport uchun chek yo'q$/, "Нет чеков для выгрузки"],
  [/^Telefondan ulanish o'chiq.*$/, "Подключение с телефона выключено."],
  [/^Login yoki parol noto'g'ri$/, "Неверный логин или пароль"],
  [/^Juda ko'p urinish.*$/, "Слишком много попыток. Повторите через 10 минут."],
  [/^Tizimga kiring$/, "Войдите в систему"],
  [/^Bu amal faqat administrator uchun$/, "Только для администратора"],
  [/^my.soliq.uz ga yuborishga ruxsatingiz yo'q$/, "У вас нет права отправлять в my.soliq.uz"],
  [/^Bu chekni faqat administrator o'chira oladi$/, "Этот чек может удалить только администратор"],
  [/^Login 3–40 ta.*$/, "Логин: 3–40 латинских букв, цифр или . _ -"],
  [/^Parol kamida 8 belgidan iborat bo'lsin$/, "Пароль не короче 8 символов"],
  [/^Bunday login bor$/, "Такой логин уже есть"],
  [/^Oxirgi administratorni.*$/, "Нельзя отключить или понизить последнего администратора"],
  [/^Agent tokeni noto'g'ri$/, "Неверный токен агента"],
  [/^Serverga ulanib bo'lmadi: (.*)$/, "Не удалось подключиться к серверу: $1"],
  [/^Avval serverga ulaning$/, "Сначала подключитесь к серверу"],
  [/^Forma to'ldirildi.*$/, "Форма заполнена. Проверьте в открывшемся окне, нажмите «Юбориш», затем «Проверить статус»."],
  [/^Diqqat: (.*)$/, "Внимание: $1"],
  [/^Chek soliqdan hali olinmagan$/, "Чек ещё не получен из налоговой"],
  [/^Yuborishni tasdiqlang$/, "Подтвердите отправку"],
  [/^Xato: (.*)$/, "Ошибка: $1"],
  [/^«(.*)»: soliqda o'lchov birligi «(.*)», miqdor esa litrda ko'rinadi$/, "«$1»: в налоговой единица «$2», а количество указано в литрах"],
  [/^Mahsulotlar yig'indisi (.*) jami to'lov (.*) bilan teng emas$/, "Сумма товаров $1 не равна итогу чека $2"],
  [/^QQS yig'indisi (.*) umumiy QQS (.*) bilan teng emas$/, "Сумма НДС по товарам $1 не равна общему НДС $2"],
  [/^«(.*)»: QQS (.*), (.*)% bo'yicha (.*) bo'lishi kerak edi$/, "«$1»: НДС $2, по ставке $3% должно быть $4"],
  [/^ishlayapti$/, "работает"],
  [/^o'chiq$/, "выключен"],
  [/^token noto'g'ri$/, "неверный токен"],
  [/^internet yo'q.*$/, "нет интернета, переподключение"],
];

let LANG = (() => { try { return localStorage.getItem("lang") || "uz"; } catch { return "uz"; } })();

function t(key, vars = {}) {
  const s = (I18N[LANG] && I18N[LANG][key]) || I18N.uz[key] || key;
  return s.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ""));
}

/* Server xabarini tanlangan tilga: oʻzbekchada apostrofni toʻgʻri belgiga almashtiradi */
function tm(msg) {
  msg = String(msg || "");
  if (LANG === "ru") {
    for (const [re, rep] of SERVER_RU) if (re.test(msg)) return msg.replace(re, rep);
    return msg;
  }
  return uzFix(msg);
}

/* oʻ, gʻ va tutuq belgisi (ʼ) — oddiy apostrof oʻrniga */
function uzFix(s) {
  return String(s).replace(/([oOgG])['‘’`]/g, "$1ʻ").replace(/([A-Za-z])['’`]([A-Za-z])/g, "$1ʼ$2");
}

function monthName(m) {
  return m ? `${MONTHS[LANG][+m.slice(5, 7) - 1]} ${m.slice(0, 4)}` : t("allMonths");
}

function applyI18n(root = document) {
  document.documentElement.lang = LANG;
  root.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = t(el.dataset.i18n)));
  root.querySelectorAll("[data-i18n-ph]").forEach((el) => (el.placeholder = t(el.dataset.i18nPh)));
  root.querySelectorAll("[data-i18n-label]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nLabel)));
}

function setLang(l) {
  LANG = l;
  try { localStorage.setItem("lang", l); } catch { /* brauzer xotirasi yoʻq */ }
}
