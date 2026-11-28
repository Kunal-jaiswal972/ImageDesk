from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from .base import WallpaperError, WallpaperService, run_system_command


class LinuxWallpaperService(WallpaperService):
    def _apply(self, image: Path) -> None:
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").casefold()
        uri = image.resolve().as_uri()

        if any(name in desktop for name in ("gnome", "unity", "cinnamon")):
            if "cinnamon" in desktop:
                schema = "org.cinnamon.desktop.background"
            else:
                schema = "org.gnome.desktop.background"
            run_system_command(
                ["gsettings", "set", schema, "picture-uri", uri],
                "set the desktop wallpaper",
            )
            if "gnome" in desktop:
                subprocess.run(
                    ["gsettings", "set", schema, "picture-uri-dark", uri],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
            return

        if "mate" in desktop:
            run_system_command(
                [
                    "gsettings", "set", "org.mate.background",
                    "picture-filename", str(image.resolve()),
                ],
                "set the MATE desktop wallpaper",
            )
            return

        if "kde" in desktop or "plasma" in desktop:
            qdbus = shutil.which("qdbus6") or shutil.which("qdbus")
            if not qdbus:
                raise WallpaperError("KDE Plasma wallpaper setting requires qdbus or qdbus6.")
            script = (
                "var ds = desktops(); for (var i = 0; i < ds.length; i++) { "
                "ds[i].wallpaperPlugin = 'org.kde.image'; "
                "ds[i].currentConfigGroup = ['Wallpaper', 'org.kde.image', 'General']; "
                f"ds[i].writeConfig('Image', {json.dumps(uri)}); "
                "}"
            )
            run_system_command(
                [
                    qdbus, "org.kde.plasmashell", "/PlasmaShell",
                    "org.kde.PlasmaShell.evaluateScript", script,
                ],
                "set the KDE Plasma desktop wallpaper",
            )
            return

        raise WallpaperError(
            "This Linux desktop environment is not configured. Supported implementations: "
            "GNOME, Unity, Cinnamon, MATE and KDE Plasma."
        )
