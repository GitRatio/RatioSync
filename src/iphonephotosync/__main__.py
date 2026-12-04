"""RatioSync entry point with an offline packaged-module diagnostic."""
from __future__ import annotations
import sys

def main() -> None:
    if sys.argv[1:] == ['--version']:
        from iphonephotosync.brand import APP_NAME, VERSION
        if sys.stdout is not None:
            print(f'{APP_NAME} {VERSION}')
        return
    if len(sys.argv) == 3 and sys.argv[1] == '--self-test':
        import importlib
        import json
        from pathlib import Path
        modules = ('iphonephotosync.gui','iphonephotosync.sync','iphonephotosync.afc_client',
            'iphonephotosync.device_info','iphonephotosync.updates','iphonephotosync.usb_setup')
        results = {}
        for name in modules:
            try:
                importlib.import_module(name)
                results[name] = 'OK'
            except Exception as exc:
                results[name] = f'{type(exc).__name__}: {exc}'
        target = Path(sys.argv[2]).resolve()
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(json.dumps(results,indent=2),encoding='utf-8')
        raise SystemExit(0 if all(value == 'OK' for value in results.values()) else 1)
    if len(sys.argv) > 1:
        from iphonephotosync.cli import main as cli_main
        raise SystemExit(cli_main())
    from iphonephotosync.gui import run_gui
    run_gui()

if __name__ == '__main__':
    main()
