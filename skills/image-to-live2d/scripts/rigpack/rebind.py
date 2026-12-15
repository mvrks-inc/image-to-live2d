"""Recreate an unmodified production rig before changing draw order or adding props."""
from pathlib import Path
from tempfile import TemporaryDirectory


def verified(build, meshfile, cfg, layout, size):
    """Return a mutable rig only after byte-for-byte comparison with its source MOC."""
    from build_avatar import bind, png, register
    w, h = png(Path(build) / 'source.png')
    expected = Path(meshfile).read_bytes()

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'model.moc3'
        model, part, layers, _ = register(cfg, w, h)
        bind(model, part, layers, layout, size)
        model.save(path)
        if path.read_bytes() == expected:
            return model
    raise ValueError('The original model and the build do not match. Give a model made by this skill, from before re-exporting')
