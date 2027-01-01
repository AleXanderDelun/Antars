"""Entry point for the independent Antars applications and infrastructure."""
import argparse


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("service", nargs="?", choices=["store", "admin", "worker", "migrate", "check", "infra-init"], default="store")
    service = parser.parse_args().service
    if service == "admin":
        from admin.main import run
    elif service == "worker":
        from worker.main import run
    elif service == "migrate":
        from core.infrastructure import migrate as run
    elif service == "infra-init":
        from core.infra_setup import run
    elif service == "check":
        from core.infrastructure import run
    else:
        from store.main import run
    run()


if __name__ == "__main__":
    main()
