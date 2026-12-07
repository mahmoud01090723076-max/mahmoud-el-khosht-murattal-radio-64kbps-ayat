#!/usr/bin/env python3
"""work/fixtures/test_gate_checks.py [--gate PATH] [--gate-run PATH] -- one fixture per check the gate
gained on 8 Dec 2026.

Every fixture imports the gate file itself and calls it; none of them re-states a predicate, so a
fixture cannot pass on a gate that has stopped implementing the rule. Run it with --gate pointing at an
older work/gate.py and every check that older gate passed as clean fails here: that is the red case,
and it is the only thing that makes the green case mean anything.

  closure-relative    a tail 30 dB below the file's own speech is silence (043056's shape)
  voiced-placed-by    a voiced placement with no rule named is refused
  three-state         number / [] measured-empty / null not-measured; absent is refused
  cut-kind-enum       the seven routes, and nothing outside them
  contiguous-join     a contiguous join must name the two tokens whose edges it sits between
  generation          a row older than the field is refused as a VERSION, and the line says which
  inferred-flag       an extended span must say it was inferred, and carry its window, pads and beams
  head-gap            a head gap accounted for by a stripped English token is not a hole
  hole-attempts       a hole may stay open only with a windowed attempt behind it
  gate-line           the gate line names the commit it came from and what was modified
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.dirname(HERE)


def load(path, name):
    d = os.path.dirname(os.path.abspath(path))
    if d not in sys.path:
        sys.path.insert(0, d)
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def rows_spans(files, cut_kind='silence', **extra):
    out = []
    for i, f in enumerate(files):
        r = {'file': f, 'start_s': float(i * 10), 'end_s': float(i * 10 + 10),
             'dur_s': 10.0, 'sha1_12': '0' * 12, 'bytes': 1, 'delta_samples': 0,
             'cc_128k': None, 'cc_64k': None, 'assertion': {'128': True, '64': True}}
        if cut_kind is not None:
            r['cut_kind'] = cut_kind
        r.update(extra)
        out.append(r)
    return out


def mk_tree(spans_rows, bounds_rows, voiced_cuts=None, coverage=None, read=True):
    """A tree the gate can be pointed at: its own work/, its own spans and bounds, an empty src/ and
    the two edition directories. No audio, so the source and count gates fail; what the fixtures read
    are the placement and coverage lines."""
    t = tempfile.mkdtemp(prefix='gatecheck-')
    os.makedirs(os.path.join(t, 'work'))
    os.makedirs(os.path.join(t, 'src'))
    os.makedirs(os.path.join(t, '128'))
    os.makedirs(os.path.join(t, '64'))
    try:
        os.symlink(os.path.join(WORK, 'tools'), os.path.join(t, 'work', 'tools'))
    except OSError:
        pass
    spans = {'source': {'sha1_12': '0' * 12, 'content_length': 1, 'range_total': 1, 'decoded_s': 1.0},
             'files': spans_rows}
    if voiced_cuts:
        spans['voiced_cuts'] = voiced_cuts
    json.dump(spans, open(os.path.join(t, 'work', 'spans_999.json'), 'w'), ensure_ascii=False)
    b = {'surah': '999', 'rows': bounds_rows}
    if read:
        os.makedirs(os.path.join(t, 'work', 'mainread_src'), exist_ok=True)
        json.dump({'file': '999001', 'words': [], 'dur_s': 10.0},
                  open(os.path.join(t, 'work', 'mainread_src', '999.json'), 'w'))
        b['read'] = 'work/mainread_src/999.json'
    if coverage is not None:
        b['coverage'] = coverage
    json.dump(b, open(os.path.join(t, 'work', 'bounds_999.json'), 'w'), ensure_ascii=False)
    return t


def run_gate(tree, gate_path):
    env = os.environ.copy()
    env['TREE'] = tree
    r = subprocess.run([sys.executable, gate_path, '--root', tree, '--surah', '999'],
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


def has(lines, *words):
    return [l for l in lines.splitlines() if all(w in l for w in words)]


# ---------------------------------------------------------------- the fixtures

def t_closure_relative(gate):
    import numpy as np
    SR = gate.SR

    def sig(speech_s, tail_s, tail_amp):
        n1 = int(speech_s * SR)
        n2 = int(tail_s * SR)
        t = np.arange(n1 + n2) / SR
        x = np.zeros(n1 + n2)
        x[:n1] = 0.30 * np.sin(2 * np.pi * 220 * t[:n1]) * (0.5 + 0.5 * np.sin(2 * np.pi * 3 * t[:n1]))
        x[n1:] = tail_amp * np.sin(2 * np.pi * 220 * t[n1:])
        return x

    # 043056's shape: the dip is 30 dB below the file's speech and the absolute route sees 0 s of it
    c = gate.closure_tail(sig(3.0, 0.32, 0.010))
    old_refuses = c['abs_tail'] < gate.MIN_TAIL
    ok1 = c['ok'] and old_refuses and 'relative' in c['route']
    # and a tail that is only 15 dB down is not silence, under either route
    c2 = gate.closure_tail(sig(3.0, 0.32, 0.060))
    ok2 = (not c2['ok']) and c2['abs_tail'] < gate.MIN_TAIL
    # a file with no measurable speech level falls back to the floor and says so
    c3 = gate.closure_tail(sig(3.0, 0.32, 0.0005) * 0.01)
    ok3 = 'fallback' in c3['route']
    return (ok1 and ok2 and ok3,
            'relative route %s (absolute route %.3f s < MIN_TAIL %.2f: the old rule refused it); '
            '15 dB tail refused by both; quiet file route %r'
            % ('pass' if c['ok'] else 'FAIL', c['abs_tail'], gate.MIN_TAIL, c3['route'][:24]))


def t_voiced_placed_by(gate):
    row = {'file': '999001', 'cut_kind': 'voiced_word_edge', 'match_ratio': 0.91, 'digits_stripped': []}
    f1 = gate.row_findings(row, 'B', True)
    named = [code for cls, code, _ in f1 if cls == 'placed_by']
    row2 = dict(row, placed_by='VOICED_EDGE: the word edge at 912.040, beam 1')
    f2 = gate.row_findings(row2, 'B', True)
    ok = named == [gate.RECORD] and 'placed_by' not in [c for c, _, _ in f2]
    # the record's own voiced_cuts list names a file whose row says nothing: still refused
    f3 = gate.row_findings({'file': '999002', 'cut_kind': 'silence_midpoint', 'match_ratio': None,
                            'digits_stripped': None}, 'B', True, {'999002'})
    ok3 = [code for cls, code, _ in f3 if cls == 'placed_by'] == [gate.RECORD]
    return (ok and ok3, 'unruled voiced placement -> %s; ruled -> none; named only in the record -> %s'
            % (named, [c for c, _, _ in f3]))


def t_three_state(gate):
    base = {'file': '999001', 'cut_kind': 'silence_midpoint'}
    absent_new = gate.row_findings(dict(base), 'B', True)
    absent_old = gate.row_findings(dict(base), 'A', True)
    wrong = gate.row_findings(dict(base, match_ratio='high', digits_stripped='none'), 'B', True)
    empty_no_read = gate.row_findings(dict(base, match_ratio=None, digits_stripped=[]), 'B', False)
    empty_with_read = gate.row_findings(dict(base, match_ratio=None, digits_stripped=[]), 'B', True)
    nulls = gate.row_findings(dict(base, match_ratio=None, digits_stripped=None), 'B', True)
    ok = (sorted(c for c, _, _ in absent_new) == ['digits_stripped', 'match_ratio']
          and all(code == gate.RECORD for _, code, _ in absent_new)
          and all(code == gate.VERSION for _, code, _ in absent_old)
          and sorted(c for c, _, _ in wrong) == ['digits_stripped', 'match_ratio']
          and [c for c, _, _ in empty_no_read] == ['digits_stripped']
          and empty_with_read == [] and nulls == [])
    return (ok, 'absent gen B -> RECORD, gen A -> VERSION; wrong types refused; [] refused with no read '
                '(%d) and allowed with one (%d); null allowed (%d findings)'
            % (len(empty_no_read), len(empty_with_read), len(nulls)))


def t_cut_kind_enum(gate):
    base = {'file': 'x', 'match_ratio': 1.0, 'digits_stripped': []}
    cj = dict(base, cut_kind='contiguous_join',
              contiguous_join={'last_token': 'العظيم', 'first_token': 'ومن'})
    good = all('cut_kind' not in [c for c, _, _ in gate.row_findings(dict(base, cut_kind=k), 'B', True)]
               for k in gate.CUT_KINDS if k != 'contiguous_join')
    good = good and 'cut_kind' not in [c for c, _, _ in gate.row_findings(cj, 'B', True)]
    bad = [gate.row_findings(dict(base, cut_kind=k), 'B', True)
           for k in ('silence', 'least_voiced_instant', '')]
    ok = good and all('cut_kind' in [c for c, _, _ in f] for f in bad)
    old = gate.row_findings({'file': 'x', 'cut_kind': 'silence'}, 'A', True)
    ok = ok and [code for c, code, _ in old if c == 'cut_kind'] == [gate.VERSION]
    return (ok, 'seven routes accepted, contiguous_join only with its two tokens; %s refused; "silence" '
                'on an old row -> VERSION' % ', '.join(repr(k) for k in ('silence',
                                                                          'least_voiced_instant', '')))


def t_contiguous_join(gate):
    """The seventh value on the owner's ruling of 8 Dec 2026: it must name its two tokens."""
    base = {'file': 'x', 'cut_kind': 'contiguous_join', 'match_ratio': 1.0, 'digits_stripped': [],
            'placed_by': 'published align_boundaries.py: no pause at any ladder step'}
    bare = [c for c, _, _ in gate.row_findings(dict(base, contiguous_join=True), 'B', True)]
    flag_only = [c for c, _, _ in gate.row_findings(base, 'B', True)]
    two = [c for c, _, _ in gate.row_findings(
        dict(base, contiguous_join={'last_token': 'العظيم', 'first_token': 'ومن'}), 'B', True)]
    half = [c for c, _, _ in gate.row_findings(
        dict(base, contiguous_join={'last_token': 'العظيم', 'first_token': '  '}), 'B', True)]
    ok = (gate.CUT_KINDS[-1] == 'contiguous_join' and 'contiguous_join' in bare
          and 'contiguous_join' in flag_only and 'contiguous_join' not in two
          and 'contiguous_join' in half)
    return (ok, 'bare flag -> contiguous_join; no field -> contiguous_join; two tokens -> clean; '
                'a blank second token -> contiguous_join')


def t_generation(gate):
    old = {'file': '999001', 'cut_kind': 'silence'}
    new = {'file': '999001', 'cut_kind': 'silence_midpoint', 'match_ratio': 0.9, 'digits_stripped': []}
    ok = gate.row_generation(old) == 'A' and gate.row_generation(new) == 'B'
    t = mk_tree(rows_spans(['999001', '999002'], cut_kind='silence'),
                [{'boundary': 1, 'cut_s': 10.0, 'status': 'cut', 'cut_kind': 'silence'}])
    code, out = run_gate(t, gate.__file__)
    vlines = has(out, 'PLACE', 'VERSION 70')
    ok = ok and bool(vlines) and any('the gate requires generation B' in l for l in out.splitlines())
    return (ok, 'row_generation A/B by fields; the tree prints %d VERSION line(s) and names the required '
                'generation' % len(vlines))


def t_inferred_flag(gate):
    base = {'file': '999001', 'cut_kind': 'run_in_token', 'match_ratio': 0.9, 'digits_stripped': [],
            'placed_by': 'RUN-IN-TOKEN: inside the first heard token'}
    f1 = gate.row_findings(dict(base, heard_s=12.0, heard_e=13.4), 'B', True)
    f2 = gate.row_findings(dict(base, heard_s=12.0, heard_e=13.4, inferred=True), 'B', True)
    f3 = gate.row_findings(dict(base, heard_s=12.0, heard_e=13.4, inferred='yes'), 'B', True)
    f4 = gate.row_findings(dict(base, heard_s=12.0, heard_e=13.4, inferred=True, window_s=20.0,
                                pads=[2.0, 2.0], beams=[1, 5]), 'B', True)
    ok = ([c for c, _, _ in f1] == ['inferred'] and [c for c, _, _ in f2] == ['inferred']
          and [c for c, _, _ in f3] == ['inferred'] and f4 == [])
    return (ok, 'extended span without the flag -> refused; flag true without window/pads/beams -> refused; '
                'a string instead of a flag -> refused; complete -> %d findings' % len(f4))


def t_head_gap(gate):
    def words(a, b, text, fill=0.9, n=12):
        out, step = [], (b - a) / n
        for i in range(n):
            s = a + i * step
            out.append({'w': '%s%d' % (text, i), 's': round(s, 3), 'e': round(s + step * fill, 3)})
        return out
    tokens = words(1.55, 5.94, 'English') + words(7.69, 11.73, 'More')
    g1 = {'start_s': 1.546, 'end_s': 5.940}
    g2 = {'start_s': 7.684, 'end_s': 11.731}
    v1 = gate.stripped_accounting(g1, tokens)
    v2 = gate.stripped_accounting(g2, tokens)
    none = gate.stripped_accounting(g1, [])
    num = gate.stripped_accounting(g1, [{'w': '2.', 's': 1.5, 'e': 5.9, 'src': 'digits_stripped'}])
    ok = v1['ok'] and v2['ok'] and 'English rendering, excluded' in v1['line'] \
        and (not none['ok']) and (not num['ok']) and 'numeral' in num['line']
    return (ok, '004\'s two head gaps excluded by stripped tokens (%s); with nothing behind it -> a hole; '
                'numeral-only -> not excluded here' % ('90%' if v1['ok'] else 'below the 80% bar'))


def t_hole_attempts(gate):
    hole = {'start_s': 1036.942, 'end_s': 1040.000, 'dur_s': 3.058, 'peak_rms': 0.31}
    a = gate.hole_attempt_verdict(dict(hole, attempts=[{'window_s': 20.0, 'hop_s': 5.0, 'pad_s': 2.0,
                                                        'heard': 'three tokens, none paired'}]), 1390.669)
    b = gate.hole_attempt_verdict(dict(hole), 1390.669)
    c = gate.hole_attempt_verdict(dict(hole, attempts=[{'window_s': 1390.669, 'hop_s': 5.0}]), 1390.669)
    d = gate.hole_attempt_verdict(dict(hole, attempts=[{'hop_s': 5.0}]), 1390.669)
    ok = a['ok'] and not b['ok'] and not c['ok'] and not d['ok'] \
        and 'whole-file window, which is not a window' in c['line']
    return (ok, 'windowed attempt -> open with evidence; no attempt -> not measured; whole-file window and '
                'no window length both rejected')


def t_gate_line(gate_run):
    prov = gate_run.provenance(WORK + '/..')
    ok = (prov['commit'] != 'no-git' and prov['gate_sha1_12']
          and prov['gate_sha1_12'] == gate_run.sha12(os.path.join(WORK, 'gate.py')))
    d = tempfile.mkdtemp(prefix='gaterun-')
    os.makedirs(os.path.join(d, 'work'))
    open(os.path.join(d, 'work', 'gate.py'), 'w').write('# a gate\n')
    open(os.path.join(d, 'tracked.txt'), 'w').write('one\n')
    subprocess.run(['git', 'init', '-q'], cwd=d)
    subprocess.run(['git', 'config', 'user.email', 'f@example.invalid'], cwd=d)
    subprocess.run(['git', 'config', 'user.name', 'fixture'], cwd=d)
    subprocess.run(['git', 'add', 'work/gate.py', 'tracked.txt'], cwd=d)
    subprocess.run(['git', 'commit', '-qm', 'fixture tree'], cwd=d)
    clean = gate_run.provenance(d)
    open(os.path.join(d, 'tracked.txt'), 'w').write('two\n')
    dirty = gate_run.provenance(d)
    ng = tempfile.mkdtemp(prefix='gaterun-nogit-')
    os.makedirs(os.path.join(ng, 'work'))
    open(os.path.join(ng, 'work', 'gate.py'), 'w').write('# a gate\n')
    nogit = gate_run.provenance(ng)
    ok2 = (clean['commit'] != 'no-git' and clean['modified'] == []
           and [m['path'] for m in dirty['modified']] == ['tracked.txt']
           and dirty['modified'][0]['sha1_12'] == gate_run.sha12(os.path.join(d, 'tracked.txt'))
           and nogit['commit'] == 'no-git')
    ok3 = ('commit %s' % clean['commit'] in gate_run.line(clean, 0)
           and 'modified 0 [none]' in gate_run.line(clean, 0)
           and 'modified 1 [tracked.txt:' in gate_run.line(dirty, 0)
           and 'commit %s' % prov['commit'] in gate_run.line(prov, 0))
    return (ok and ok2 and ok3,
            'clean tree names commit %s and no modifications; a modified file is listed with its hash; '
            'a tree with no git says no-git rather than a commit' % prov['commit'][:7])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gate', default=os.path.join(WORK, 'gate.py'))
    ap.add_argument('--gate-run', default=os.path.join(WORK, 'gate_run.py'))
    a = ap.parse_args()
    print('gate under test: %s' % os.path.abspath(a.gate))
    try:
        gate = load(os.path.abspath(a.gate), 'gate')
    except Exception as e:
        print('FAIL load: the gate could not be imported: %s' % e)
        return 1
    try:
        gate_run = load(os.path.abspath(a.gate_run), 'gate_run')
    except Exception as e:
        print('FAIL load gate_run: %s' % e)
        return 1
    tests = [('closure-relative', t_closure_relative, (gate,)),
             ('voiced-placed-by', t_voiced_placed_by, (gate,)),
             ('three-state', t_three_state, (gate,)),
             ('cut-kind-enum', t_cut_kind_enum, (gate,)),
             ('contiguous-join', t_contiguous_join, (gate,)),
             ('generation', t_generation, (gate,)),
             ('inferred-flag', t_inferred_flag, (gate,)),
             ('head-gap', t_head_gap, (gate,)),
             ('hole-attempts', t_hole_attempts, (gate,)),
             ('gate-line', t_gate_line, (gate_run,))]
    bad = 0
    for name, fn, args in tests:
        try:
            ok, detail = fn(*args)
        except Exception as e:
            ok, detail = False, 'raised %s: %s' % (type(e).__name__, e)
        print('%s %-17s %s' % ('PASS' if ok else 'FAIL', name, detail))
        bad += 0 if ok else 1
    print('%d of %d checks pass' % (len(tests) - bad, len(tests)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
