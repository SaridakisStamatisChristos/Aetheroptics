"""Select a recorded branch using explicit ancestry, never string prefixes."""
def related_segments(rows, selected):
    parents={row["id"]:row["parent_id"] for row in rows}
    if selected not in parents:return set()
    children={}
    for child,parent in parents.items():
        children.setdefault(parent,[]).append(child)
    ancestors=set()
    node=selected
    while node in parents and node not in ancestors:
        ancestors.add(node);node=parents[node]
    descendants=set();pending=[selected]
    while pending:
        node=pending.pop()
        if node in descendants:continue
        descendants.add(node);pending.extend(children.get(node,()))
    return ancestors|descendants
