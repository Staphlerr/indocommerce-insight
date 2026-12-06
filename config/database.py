"""CockroachDB connection configuration shared by Django and the CSV loader."""

from urllib.parse import parse_qs, unquote, urlsplit

URL_ERROR = "COCKROACH_DATABASE_URL must be a PostgreSQL URI with sslmode=verify-full"
SUPPORTED_OPTIONS = {
    "sslmode", "sslrootcert", "sslcert", "sslkey", "options",
    "application_name", "connect_timeout",
}


def cockroach_database_config(url: str, *, allow_insecure_local: bool = False) -> dict:
    try:
        parsed = urlsplit(url)
        port = parsed.port or 26257
        query = parse_qs(parsed.query, keep_blank_values=True)
        if (parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname
                or parsed.fragment or not 1 <= port <= 65535):
            raise ValueError
    except ValueError:
        raise ValueError(URL_ERROR) from None
    if set(query) - SUPPORTED_OPTIONS or any(len(values) != 1 for values in query.values()):
        raise ValueError("Unsupported or duplicate CockroachDB connection option")
    options = {key: values[0] for key, values in query.items()}
    mode = options.get("sslmode")
    local_insecure = (
        allow_insecure_local and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        and mode == "disable"
    )
    if mode != "verify-full" and not local_insecure:
        raise ValueError(URL_ERROR + "; local sslmode=disable requires COCKROACH_ALLOW_INSECURE_LOCAL=true")
    try:
        timeout = int(options.get("connect_timeout", "10"))
        if not 1 <= timeout <= 60:
            raise ValueError
    except ValueError:
        raise ValueError("connect_timeout must be between 1 and 60 seconds") from None
    options["connect_timeout"] = timeout
    options.setdefault("application_name", "indocommerce-insight")
    name = unquote(parsed.path.removeprefix("/"))
    if not name or "/" in name:
        raise ValueError("COCKROACH_DATABASE_URL must include one database name")
    return {
        "ENGINE": "django_cockroachdb",
        "NAME": name,
        "USER": unquote(parsed.username or "root"),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname,
        "PORT": port,
        "OPTIONS": options,
        "CONN_MAX_AGE": 0,
        "CONN_HEALTH_CHECKS": True,
    }
