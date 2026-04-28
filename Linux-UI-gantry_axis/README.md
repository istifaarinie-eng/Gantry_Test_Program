# Tkinter Frontend (Dark + Resizable)

A modular Tkinter starter UI with:

- Resizable window layout
- Dark theme styling
- Left sidebar navigation
- Dedicated logo area at the top-left
- Clear folder structure for pages, components, and services
- WPF-like flow: ModuleMain -> GantryModulePage -> GantryAxisPage

## Structure

```text
tkinter-frontend/
  main.py
  app/
    main_window.py
    theme.py
    components/
      sidebar.py
      topbar.py
    pages/
      home_page.py
      dashboard_page.py
      settings_page.py
      gantry_module_page.py
      gantry_axis_page.py
      vacuum_module_page.py
      robot_module_page.py
    models/
      gantry_axis_state.py
    config/
      gantry_axis_config.py
    services/
      navigation_service.py
      module_grpc_service.py
    viewmodels/
      module_main_viewmodel.py
      gantry_module_page_viewmodel.py
      gantry_axis_viewmodel.py
```

## Run

## Install

Create and activate a virtual environment, then install the Python dependencies:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS/Linux:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

If you only want the missing package fix for the current environment, run:

```bash
pip install grpcio protobuf
```

The frontend gRPC client expects the backend to be reachable at `127.0.0.1:50051` by default.
If your backend is on another machine, set `NXS_GRPC_TARGET` before running the app, for example:

Windows PowerShell:

```powershell
$env:NXS_GRPC_TARGET = "192.168.1.20:50051"
python main.py
```

macOS/Linux:

```bash
export NXS_GRPC_TARGET=192.168.1.20:50051
python main.py
```

```bash
python main.py
```

## Customize

- Colors and fonts: `app/theme.py`
- Sidebar items and logo block: `app/components/sidebar.py`
- New pages: add files in `app/pages/` and register in `app/main_window.py`
- Service layer: add shared logic in `app/services/`
- WPF-style command handlers: `app/viewmodels/module_main_viewmodel.py`
- gRPC hooks for module actions: `app/services/module_grpc_service.py`

## Gantry Flow

- Module page (`home_page.py`) -> `GANTRY` tile
- Gantry overview page (`gantry_module_page.py`) -> faceplate select
- Gantry axis page (`gantry_axis_page.py`) -> axis control and motion commands

`TopViewCar.png` is loaded from `app/resources/TopViewCar.png` and scaled responsively.
