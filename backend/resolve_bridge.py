"""Minimal opt-in Resolve scripting bridge. No automatic timeline modifications."""
import importlib,pathlib
def current():
    module=importlib.import_module('DaVinciResolveScript')
    resolve=module.scriptapp('Resolve')
    if resolve is None:raise RuntimeError('Resolve scripting unavailable')
    project=resolve.GetProjectManager().GetCurrentProject()
    if project is None:raise RuntimeError('No current project')
    return project
def import_media(paths,*,confirm=False,project=None):
    if not confirm:raise ValueError('Explicit import approval required')
    files=[str(pathlib.Path(x).resolve()) for x in paths]
    if not files or any(not pathlib.Path(p).is_file() for p in files):raise ValueError('Missing source')
    p=project if project is not None else current()
    items=p.GetMediaPool().ImportMedia(files)
    if not items or len(items)!=len(files):raise RuntimeError('Import failed or partial; inspect media pool')
    return items
