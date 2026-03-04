import database

conn_html = database.connect_html()
conn_parse = database.connect_parse()


for row in conn_html.execute("SELECT * FROM html WHERE is_valid IS NULL"):
    is_valid = None
    content = row["content"]
    if len(content) < 10:
        is_valid = False
    if "You need to enable JavaScript to run this app." in content:
        is_valid = False

    forbids = [
        "<h1>403 Forbidden</h1>",
        "<h1>Forbidden</h1>",
        "<hr><center>nginx</center>",
        "Access to resource was blocked",
        "The script encountered an error and will be aborted.",
        '<script src="/__qrator/qauth.js" charset="utf-8"></script>',
        "<p>Для разблокировки предоставьте информацию с этой страницы в службу поддержки сайта</p>",
        "<h1>403</h1>",
        "<title>Страница не найдена</title>",
        "You don't have permission to access",
        "Client does not have access rights to the content",
        "<p>If you are not a bot, please copy the report and send it to our support team.</p>",
        # below only appears on 200-status pages
        "Страница, на которую Вы пытаетесь перейти не найдена.",
        "<title>Document</title>",
        'href="https://yandex.ru/support/smart-captcha/problems.html',
        "<h1>Центр вакцинопрофилактики «ДИАВАКС» прекратил свою работу</h1>",
    ]
    for f in forbids:
        if f in content:
            is_valid = False

    if row["status"] >= 400:
        is_valid = False

    if is_valid is not None:
        conn_html.execute(
            "UPDATE html SET is_valid = ? WHERE id = ?", (is_valid, row["id"])
        )
        conn_html.commit()

for row in conn_parse.execute("SELECT * FROM parsed WHERE is_valid IS NULL"):
    is_valid = None
    content = row["content"]

    if content == "" or content == "null":
        is_valid = False

    if is_valid is not None:
        conn_parse.execute(
            "UPDATE parsed SET is_valid = ? WHERE id = ?", (is_valid, row["id"])
        )
        conn_parse.commit()
