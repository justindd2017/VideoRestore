"""Explicit offline research-model runner. No automatic downloads or arbitrary LLM commands."""
import pathlib,subprocess,json,hashlib,sys
def verified_checkout(root,revision):
    root=pathlib.Path(root).resolve()
    if not root.is_dir() or not isinstance(revision,str) or len(revision)!=40 or any(c not in '0123456789abcdef' for c in revision):raise ValueError('Supply trusted checkout and exact Git revision')
    actual=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    if actual!=revision:raise ValueError('Checkout revision mismatch')
    if subprocess.check_output(['git','-C',str(root),'status','--porcelain','--untracked-files=no'],text=True).strip():raise ValueError('Tracked checkout modifications present')
    return root
def run_tape(source,output,root,revision,python,*,confirm=False):
    if not confirm:raise ValueError('Confirm local execution and license review')
    root=verified_checkout(root,revision);source=pathlib.Path(source).resolve();output=pathlib.Path(output).resolve();python=pathlib.Path(python).resolve()
    if not source.is_file() or output.exists() or not python.is_file():raise ValueError('Existing input/interpreter and new output required')
    script=root/'real_world_inference.py'
    if not script.is_file():raise ValueError('TAPE real_world_inference.py not found')
    output.mkdir(parents=True)
    subprocess.run([str(python),str(script),'--input-path',str(source),'--output-path',str(output)],cwd=root,check=True)
    files=[str(p.relative_to(output)) for p in output.rglob('*') if p.is_file()]
    if not files:raise RuntimeError('TAPE returned no output files')
    manifest={'engine':'TAPE','revision':revision,'source':str(source),'outputs':files,'validated':False}
    (output/'videorestore-manifest.json').write_text(json.dumps(manifest,indent=2))
    return manifest
def run_reviewed_swin(source,output,root,revision,python,script,args,*,confirm=False):
    # Upstream research demo interfaces vary. Require explicit operator-supplied CLI template.
    if not confirm:raise ValueError('Confirm trusted script and license review')
    root=verified_checkout(root,revision);src=pathlib.Path(source).resolve();dst=pathlib.Path(output).resolve();exe=pathlib.Path(python).resolve();s=(root/script).resolve()
    if not s.is_relative_to(root) or not s.is_file() or s.suffix!='.py' or not src.is_file() or dst.exists() or not exe.is_file():raise ValueError('Invalid source, script or output')
    if not isinstance(args,list) or not all(isinstance(a,str) for a in args) or not any('{input}' in a for a in args) or not any('{output}' in a for a in args):raise ValueError('Explicit input/output placeholders required')
    cmd=[str(exe),str(s)]+[a.replace('{input}',str(src)).replace('{output}',str(dst)) for a in args]
    subprocess.run(cmd,cwd=root,check=True)
    if not dst.exists():raise RuntimeError('No expected output produced')
    return dst
