#!/usr/bin/env python3
"""work/gate_run.py --root DIR --surah NNN [--master PATH] -- the required form of a gate line.

It sets TREE to the tree it is about to check, runs THAT TREE'S OWN work/gate.py (never a copy from
somewhere else), and appends one provenance line:

  GATE-LINE tree <path> commit <sha> branch <branch> modified <n> [<path>:<sha1_12> ...] gate.py <sha1_12> at <UTC> exit <code>

A gate line is evidence only when the gate that produced it is the one on main. The commit says which
gate ran; the modified list says what was not committed when it ran, so a line from an unpatched or
dirty tree can be told apart from a line from main. A tree that is not a git tree prints commit
no-git, which is a fact a reader can see rather than a line that looks like a commit.
"""
import argparse
import datetime
import hashlib
import os
import subprocess
import sys


def sha12(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:12]


def git(root, *args, raw=False):
    # raw keeps the two status columns of `git status --porcelain`: stripping the output eats the
    # leading space of " M path" and turns every path into its own tail.
    r = subprocess.run(['git', '-C', root] + list(args), capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return r.stdout if raw else r.stdout.strip()


def provenance(root):
    """What was actually on disk when the gate ran: the commit, the branch, and every modified path
    with the hash of the version that ran."""
    root = os.path.abspath(root)
    gp = os.path.join(root, 'work', 'gate.py')
    commit = git(root, 'rev-parse', 'HEAD')
    branch = git(root, 'rev-parse', '--abbrev-ref', 'HEAD')
    modified = []
    for line in (git(root, 'status', '--porcelain', raw=True) or '').splitlines():
        p = line[3:].strip()
        if ' -> ' in p:
            p = p.split(' -> ')[-1]
        q = os.path.join(root, p)
        modified.append({'path': p, 'sha1_12': sha12(q) if os.path.isfile(q) else None})
    return {'tree': root, 'commit': commit or 'no-git', 'branch': branch or 'no-git',
            'modified': modified,
            'gate_sha1_12': sha12(gp) if os.path.exists(gp) else None}


def line(prov, code):
    mods = ' '.join('%s:%s' % (m['path'], m['sha1_12']) for m in prov['modified']) or 'none'
    return ('GATE-LINE tree %s commit %s branch %s modified %d [%s] gate.py %s at %s exit %s'
            % (prov['tree'], prov['commit'], prov['branch'], len(prov['modified']), mods,
               prov['gate_sha1_12'] or 'missing',
               datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), code))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=os.path.abspath('.'))
    ap.add_argument('--surah', required=True)
    ap.add_argument('--master', default='')
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    gp = os.path.join(root, 'work', 'gate.py')
    if not os.path.exists(gp):
        print('GATE-RUN %s has no work/gate.py -> nothing ran' % root)
        return 2
    prov = provenance(root)
    env = os.environ.copy()
    env['TREE'] = root
    env.setdefault('SPANROOT', root)
    cmd = [sys.executable, gp, '--root', root, '--surah', a.surah]
    if a.master:
        cmd += ['--master', a.master]
    r = subprocess.run(cmd, env=env)
    print(line(prov, r.returncode))
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())
