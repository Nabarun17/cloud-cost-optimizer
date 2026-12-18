import sys

if sys.version_info < (3, 10):
    sys.exit("Python 3.10 or newer is required.")

from optimizer.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
