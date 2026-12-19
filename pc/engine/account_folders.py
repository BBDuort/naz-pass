from .vault_schema import new_id


AUTO_SAVED = "Auto-Saved"


def ensure_auto_saved_folder(vault):
    children = vault["accounts"]["children"]
    for child in children:
        if child["type"] == "folder" and child["name"].lower() == AUTO_SAVED.lower():
            return child
    folder = {"id": new_id(), "name": AUTO_SAVED, "type": "folder", "children": []}
    children.append(folder)
    return folder
