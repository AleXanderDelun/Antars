"""Entry point for the independent Antars applications and infrastructure."""
import argparse


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("service", nargs="?", choices=["store", "admin", "worker", "migrate", "check", "infra-init", "db-init", "to-postgres"], default="store")
    parser.add_argument("--confirm-stopped", action="store_true", help="магазин, админка и worker остановлены")
    parser.add_argument("--copy-only", action="store_true", help="перенос без изменения DATABASE_URL")
    parser.add_argument("--port", type=int, help="локальный порт PostgreSQL для db-init")
    parser.add_argument("--admin-user", help="имя администратора PostgreSQL для db-init")
    parser.add_argument("--ask-password", action="store_true", help="ввести пароль администратора вручную")
    parser.add_argument("--reset-store-password", action="store_true",
                        help="восстановить пароль только роли пустой базы магазина при ошибке аутентификации")
    args = parser.parse_args()
    service = args.service
    if service != "db-init" and (args.port is not None or args.admin_user is not None or args.ask_password or args.reset_store_password):
        parser.error("Эти параметры предназначены только для db-init")
    if service == "to-postgres":
        from core.postgres_transfer import run
        return run(args.confirm_stopped, args.copy_only)
    if args.confirm_stopped or args.copy_only:
        parser.error("Эти параметры предназначены только для to-postgres")
    if service == "db-init":
        from core.postgres_setup import run
        return run(args.port, args.admin_user, args.ask_password, args.reset_store_password)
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
