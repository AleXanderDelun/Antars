"""Optional launcher for both Antars applications."""
import argparse


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("service", nargs="?", choices=["store", "admin"], default="store")
    if parser.parse_args().service == "admin":
        from admin.main import run
    else:
        from store.main import run
    run()


if __name__ == "__main__":
    main()
