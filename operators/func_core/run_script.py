"""Run a Text Editor datablock as a script."""

import bpy


def run_text_block_by_exec(text_name: str):
    text = bpy.data.texts.get(text_name)
    if not text:
        raise RuntimeError(f"Text '{text_name}' not found")

    filename = f"<Text:{text_name}>"
    g = {
        "__name__": "__main__",
        "__file__": filename,
        "bpy": bpy,
    }
    compiled = compile(text.as_string(), filename, "exec")
    exec(compiled, g, {})


def run_text_block(text_name: str):
    """Prefer ``text.run_script`` via a Text Editor override; fall back to exec."""
    text = bpy.data.texts.get(text_name)
    if not text:
        raise RuntimeError(f"Text '{text_name}' not found")

    try:
        win = bpy.context.window
        if win is not None:
            area = next((a for a in win.screen.areas if a.type == "TEXT_EDITOR"), None)
            if area is not None:
                region = next((r for r in area.regions if r.type == "WINDOW"), None)
                if region is not None:
                    with bpy.context.temp_override(
                        window=win, area=area, region=region, edit_text=text
                    ):
                        bpy.ops.text.run_script()
                    return
    except Exception:
        pass

    run_text_block_by_exec(text_name)
