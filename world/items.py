"""Fight Motion world - all items. Importing this fills kit.ITEMS (name -> builder) and kit.KIND."""
import importlib

for _m in ("items_gym", "items_gear", "items_ring", "items_set", "items_places"):
    try:
        importlib.import_module(_m)
    except ModuleNotFoundError as exc:
        if exc.name != _m:
            raise
