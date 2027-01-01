import getpass, json
from datetime import date
from jarvis import google_read as g

address = input("Gmail address: ").strip()
password = getpass.getpass("App password (hidden, right-click to paste, then Enter): ").replace(" ", "")
link = getpass.getpass("Secret iCal link (hidden, right-click to paste, then Enter): ").strip()
g.CONFIG.parent.mkdir(exist_ok=True)
g.CONFIG.write_text(json.dumps({"email": address, "app_password": password, "calendar_url": link}), encoding="utf-8")
for name, test in (("Gmail", lambda: g.mails(1)), ("Calendar", lambda: g.events(date.today()))):
    try:
        test()
        print(name + ": OK")
    except Exception as err:
        print(name + ": FAILED (" + type(err).__name__ + ")")
