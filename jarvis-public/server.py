"""Jarvis launcher.   python3 server.py            start Jarvis
                      python3 server.py --check    self-check
                      python3 server.py --models   list Gemini models your key can use"""
import sys


def main():
    args = sys.argv[1:]
    if "--check" in args:
        from jarvis import doctor
        sys.exit(doctor.check())
    if "--models" in args:
        from jarvis import doctor
        sys.exit(doctor.models())
    from jarvis import app
    from jarvis import phone
    phone.start()
    app.run()


if __name__ == "__main__":
    main()
