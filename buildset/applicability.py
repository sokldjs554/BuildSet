"""Check reviewed document/model bindings before retrieving a pull-up constraint."""


def resolve_device(facts):
    scope = facts["scope"]
    source = scope["source"]
    digest = facts["sources"].get(source["doc"], {}).get("sha256")
    device = scope["device"]
    ref = scope["driver"]
    part = facts["parts"][ref]
    board = part["board"]
    info = dict(device=device, driver=ref, sha256=digest, page=source.get("page"))

    def hold(reason):
        return dict(**info, status="review", reason=reason)

    entries = [
        row
        for row in facts.get("device_rules", [])
        if row["device"] == device
        and row["sha256"] == digest
        and row["page"] == source.get("page")
    ]
    if not entries:
        return hold("unregistered_document")
    if len(entries) != 1:
        return hold("ambiguous_document")
    rule = entries[0]
    info.update(manufacturer=rule["manufacturer"], revision=rule["revision"])
    allowed = rule["labels"]
    # Only the outside whitespace is insignificant. Never infer a suffix.
    labels = {"pcb": board.get("value"), "schematic": part["symbol"].get("value")}
    if ref in facts.get("bom", {}):
        labels["bom"] = facts["bom"][ref].get("value")
    for origin, label in labels.items():
        if not isinstance(label, str) or label.strip() not in allowed:
            return hold("unregistered_" + origin + "_label")
    if ref in facts.get("bom", {}):
        item = facts["bom"][ref]
        package = item.get("package")
        if package and package not in rule["bom_packages"]:
            return hold("unverified_bom_package")
        if item.get("dnp") == "DNP":
            return hold("driver_not_fitted")
    if board.get("package") not in rule["footprints"]:
        return hold("unverified_footprint")
    return dict(**info, status="matched", reason=None)
