# NautilusTrader IB connection patch

## Symptom

Live IB connects (Gateway logs show server/client version) but Python fails with:

- `AttributeError: 'NoneType' object has no attribute 'serverVersion'` in  
  `nautilus_trader/adapters/interactive_brokers/client/connection.py` inside `_process_server_version`
- Sometimes followed by misleading IB **502** messages

## Cause

In some `nautilus-trader` builds, `_process_server_version` assigns  
`self._eclient.decoder.serverVersion` before `decoder` exists. The decoder is created on the next line in `_connect`.

## Apply the fix

Patches are idempotent and live under `patches/`.

```bash
make setup
```

`make setup` runs `uv sync` and `uv run patches/apply_all.py`. To re-apply after upgrading `nautilus-trader`:

```bash
uv run patches/patch_nautilus_ib_connection.py
# or
make patch-nautilus-ib
```

Remove local patches when upstream ships an equivalent fix.

## Manual edit

In `connection.py`, inside `_process_server_version`, delete:

`self._eclient.decoder.serverVersion = server_version`

(`serverVersion_` is already set; `Decoder(...)` is constructed immediately afterward.)
