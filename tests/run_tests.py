from __future__ import annotations

from test_player import run as run_player_tests
from test_recorder import run as run_recorder_tests
from test_screen_utils import run as run_screen_utils_tests
from test_serializer import run as run_serializer_tests


def main() -> None:
    run_serializer_tests()
    run_screen_utils_tests()
    run_player_tests()
    run_recorder_tests()
    print("tests-ok")


if __name__ == "__main__":
    main()
