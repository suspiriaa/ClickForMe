"""Application entry point for packaged or source-based execution."""

from .ui import ClickForMeApp


def main() -> None:
    app = ClickForMeApp()
    app.run()


if __name__ == "__main__":
    main()
