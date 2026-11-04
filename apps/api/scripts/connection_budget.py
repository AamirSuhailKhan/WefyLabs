"""Calculate declared maximum DB demand, including replicas and release overlap.

Capacity must be supplied from verified database/pooler settings; it is never inferred
from a vendor name or local test. This check does not query a hosted database.
"""
import argparse
import json
import re
from pathlib import Path
import yaml


def positive(value, name, minimum=1):
    number = int(value)
    if number < minimum:
        raise ValueError(f"{name} must be at least {minimum}; unbounded pools are not accepted")
    return number


def calculate(config, capacity, reserve=10, overlap=2, minimum_headroom=20):
    capacity = positive(capacity, "capacity")
    reserve = positive(reserve, "reserve", 0)
    overlap = positive(overlap, "overlap")
    minimum_headroom = positive(minimum_headroom, "minimum_headroom", 0)
    components = []
    for service in config.get("services", []):
        name = service.get("name", "")
        env = {item["key"]: item.get("value") for item in service.get("envVars", [])}
        if "DATABASE_URL" not in env:
            continue
        if str(env.get("DATABASE_USE_NULLPOOL", "")).lower() in ("true", "1"):
            raise ValueError(f"{name}: NullPool requires a separate active-query concurrency bound")
        scale = service.get("scaling") or service.get("autoscaling") or {}
        replicas = positive(scale.get("maxInstances", service.get("numInstances", 1)), name + " replicas")
        command = service.get("startCommand", "")
        if re.search(r"\bbeat\b", command):
            processes = 1
        elif re.search(r"\bcelery\b", command):
            autoscale = re.search(r"--autoscale(?:=|\s+)(\d+),\d+", command)
            concurrency = re.search(r"--concurrency(?:=|\s+)(\d+)", command)
            if not autoscale and not concurrency:
                raise ValueError(f"{name}: declare worker concurrency explicitly")
            processes = positive((autoscale or concurrency).group(1), name + " processes")
        else:
            if env.get("WORKERS") is None:
                raise ValueError(f"{name}: declare API process count explicitly")
            processes = positive(env["WORKERS"], name + " processes")
        pool = positive(env.get("DATABASE_POOL_SIZE"), name + " pool")
        overflow = positive(env.get("DATABASE_MAX_OVERFLOW"), name + " overflow", 0)
        steady = replicas * processes * (pool + overflow)
        components.append(dict(service=name, max_replicas=replicas, explicit_replica_bound=bool(scale or "numInstances" in service), processes=processes, pool=pool, overflow=overflow, steady_connections=steady, overlap_connections=steady*overlap))
    if not components:
        raise ValueError("No declared database services found")
    steady = sum(item["steady_connections"] for item in components) + reserve
    peak = sum(item["overlap_connections"] for item in components) + reserve
    headroom = capacity - peak
    return dict(capacity_source="operator-supplied; verify against actual database and pooler configuration", capacity=capacity, reserve=reserve, deployment_overlap_factor=overlap, components=components, steady_connections=steady, peak_connections=peak, headroom=headroom, minimum_headroom=minimum_headroom, fits=headroom >= minimum_headroom)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--capacity", type=int, required=True)
    parser.add_argument("--reserve", type=int, default=10)
    parser.add_argument("--overlap", type=int, default=2)
    parser.add_argument("--minimum-headroom", type=int, default=20)
    args = parser.parse_args()
    result = calculate(yaml.safe_load(args.manifest.read_text(encoding="utf-8")), args.capacity, args.reserve, args.overlap, args.minimum_headroom)
    print(json.dumps(result, indent=2))
    return 0 if result["fits"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
