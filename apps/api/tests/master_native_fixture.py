"""Exact targets for the dedicated local PostgreSQL verification container."""


def is_master_postgres_fixture(target):
    return (
        target.get_backend_name() == "postgresql"
        and target.database == "wefylabs_master_test"
        and (target.host, target.port)
        in {
            ("localhost", 55432),
            ("127.0.0.1", 55432),
            ("wefylabs-master-postgres", 5432),
        }
    )
