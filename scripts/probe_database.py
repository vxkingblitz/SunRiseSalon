"""Execute separately in each service, using only its own credentials."""
import psycopg
from app.settings import load_settings

url = load_settings().database_url
assert url.host == "postgres" and (url.port or 5432) == 5432
service = url.database
assert service in {"identity", "salon"} and url.username == service + "_app"

def connect(target):
    return psycopg.connect(url.set(drivername="postgresql", database=target).render_as_string(hide_password=False), connect_timeout=3)

with connect(service) as connection:
    assert connection.execute("SELECT current_database(), current_user").fetchone() == (service, service + "_app")
    assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (service + "_0002",)
    assert connection.execute("SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname=current_user").fetchone() == (False, False, False)
for target in {"identity", "salon", "postgres", "template1"} - {service}:
    try:
        connection = connect(target)
    except psycopg.OperationalError as error:
        assert "permission denied for database" in str(error)
    else:
        connection.close()
        raise AssertionError("Foreign database allowed")
print("PASS database |", service, "own revision, identity and denied foreign/system CONNECT")
