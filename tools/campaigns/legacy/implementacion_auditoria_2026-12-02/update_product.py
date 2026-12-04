from pathlib import Path
p=Path(__file__).parent/'runtime/src/fms/orchestration/product_tasks.py'
s=p.read_text().replace('import signal','import shutil\nimport signal')
s=s.replace('from fms.orchestration.state import atomic_json, locked','from fms.orchestration.state import atomic_json, locked\nfrom fms.orchestration.provider_io import private_directory, provider_environment')
a=s.index('def private_env():');b=s.index('def run_process',a)
s=s[:a]+'''def private_bytes(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        stage = Path(output.name)
        try:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
            stage.replace(path)
        finally:
            stage.unlink(missing_ok=True)


def apply_pending(area, record, staging):
    """Roll the same authorized proposal forward after a crash, checking all preimages first."""
    current = {}
    for name, change in record['edits'].items():
        path = scoped_file(area, name)
        current[name] = sha(path.read_bytes()) if path.is_file() else None
        if current[name] not in (change['before'], change['after']) or sha(change['text'].encode()) != change['after']:
            raise ValueError(f'product transaction conflict at {name}')
    for name, change in record['edits'].items():
        if current[name] == change['after']:
            continue
        path = scoped_file(area, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=staging, delete=False) as output:
            stage = Path(output.name)
            try:
                output.write(change['text'].encode())
                output.flush()
                os.fchmod(output.fileno(), change['mode'])
                os.fsync(output.fileno())
                stage.replace(path)
                fd = os.open(path.parent, os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            finally:
                stage.unlink(missing_ok=True)


''' + s[b:]
s=s.replace('stderr=subprocess.STDOUT, start_new_session=True)','stderr=subprocess.STDOUT, start_new_session=True, umask=0o077)')
s=s.replace("    kind = 'codex'","    kind = 'codex'\n    requires_decision = True")
s=s.replace("        self.validate_area(Path(context['project_root']).resolve(), role, task)", """        area = self.validate_area(Path(context['project_root']).resolve(), role, task)
        if not isinstance(context.get('prompt'), str) or not context['prompt'].strip():
            raise ValueError('missing product instructions')
        if context.get('source_snapshot') != snapshot(area):
            raise ValueError('stale product invocation')
        if not shutil.which(self.executable):
            raise BackendUnavailable('configured product backend executable is unavailable')
        for check in self.policy.checks:
            if not shutil.which(check.argv[0]):
                raise ValueError(f'configured check executable is unavailable: {check.name}')""")
s=s.replace("""        out.mkdir(mode=0o700, parents=True, exist_ok=True)
        out.chmod(0o700)
        deadline = time.monotonic() + budget.max_wall_time
        with locked(out):
            return self._run(role, task, context, area, out, deadline)""","""        private_directory(out)
        staging = private_directory(root/'state'/'product-transactions'/sha(os.fsencode(area)))
        deadline = time.monotonic() + budget.max_wall_time
        with locked(staging):
            prior = staging/'pending.json'
            if prior.is_file():
                record = json.loads(prior.read_bytes())
                if record['status'] != 'published':
                    if set(record['edits']) - set(self.policy.writes):
                        raise ValueError('pending publication requires the original write scope')
                    apply_pending(area, record, staging)
                    record['status'] = 'published'
                    atomic_json(prior, record)
            return self._run(role, task, context, area, out, deadline, staging)""")
s=s.replace('def _run(self, role, task, context, area, out, deadline):','def _run(self, role, task, context, area, out, deadline, staging):')
s=s.replace('env = private_env()', 'env = provider_environment(codex=True)')
s=s.replace("(out/'provider.log').write_bytes(raw)","private_bytes(out/'provider.log',raw)")
a=s.index('        changes = {}');b=s.index('        after = snapshot(area)',a)
s=s[:a]+'''        changes = {}
        publication = {}
        for name, (original, updated) in edits.items():
            path = scoped_file(area, name)
            changes[name] = dict(before=sha(original) if original is not None else None, after=sha(updated.encode()))
            publication[name] = dict(**changes[name], text=updated, mode=path.stat().st_mode & 0o777 if path.exists() else 0o600)
        if publication:
            record = dict(invocation=context['invocation_id'], status='applying', edits=publication)
            atomic_json(staging/'pending.json', record)
            apply_pending(area, record, staging)
            record['status'] = 'published'
            atomic_json(staging/'pending.json', record)
''' +s[b:]
s=s.replace("test_env = {**env,","test_env = {**provider_environment(),")
s=s.replace("(out/filename).write_bytes(output)","private_bytes(out/filename,output)")
p.write_text(s)
