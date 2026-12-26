"""Valida a topologia produzida por compose config --format json sem imprimir os segredos."""
import json
import sys

stack = json.load(sys.stdin)
services = stack["services"]
for name, service in services.items():
    if name != "caddy" and service.get("ports"):
        raise SystemExit(f"porta externa indevida em {name}")
assert {int(p["published"]) for p in services["caddy"]["ports"]} == {80, 443}
assert set(services["backend"]["networks"]) >= {"internal", "external", "proxy"}
assert set(services["db"]["networks"]) == {"internal"}
assert set(services["redis"]["networks"]) == {"internal"}
assert "public" in services["frontend"]["networks"]
assert set(services["caddy"]["networks"]) == {"public", "proxy"}
assert services["backend"]["environment"]["APP_ENV"] == "production"
assert services["migrate"]["environment"]["APP_ENV"] == "production"
assert services["backend"]["environment"]["FORWARDED_ALLOW_IPS"] == (
    services["caddy"]["networks"]["proxy"]["ipv4_address"]
)
assert services["frontend"]["build"]["args"]["NEXT_PUBLIC_API_URL"].startswith("https://")
print("Topologia de produção validada")
