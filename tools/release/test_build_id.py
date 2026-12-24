# Self-test of the build id (scripts/install_dlc.py build_id, record_is_kit, reuse_present, resume_stage) on made-up files:
#  1. the id follows the finished files alone: not the patches, sources, order, name, packing or the kit's own field;
#  2. a record without an id (older installer): the same name and every file by its content - packed otherwise and audio
#     encoded here are the same build, one changed, missing or extra file is not, whatever the record's lists say;
#  3. files taken over from mods/ and from a stopped install: only what this kit makes, also when the name is the same.
# usage: python -I tools/release/test_build_id.py   (exit 0 = all checks passed)
import copy, hashlib, json, os, struct, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
for q in ('scripts', 'tools'): sys.path.insert(0, os.path.join(HERE, '..', '..', q))
import install_dlc as I

md5 = lambda b: hashlib.md5(b).hexdigest()   # noqa: E731
RAW = b'a made-up DRM, decompressed ' * 5000


def mul(audio):
    """a made-up .mul: header, one audio block (block and audio header, 72 bytes of IMA data)"""
    return struct.pack('<4I', 44100, 0, 64, 2) + bytes(2032) + struct.pack('<4I', 0, 88, 0, 0) + struct.pack('<4I', 72, 0, 0, 0) + audio * 72


def write(root, files):
    for rel, b in files.items():
        p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as fh: fh.write(b)


def main():
    fails = []

    def check(ok, what):
        print('%s %s' % ('ok  ' if ok else 'FAIL', what))
        if not ok: fails.append(what)

    AF = I.audio_tools(); kit_audio, here_audio = mul(b'\x11'), mul(b'\x22')
    check(AF.mute_mul(kit_audio) == AF.mute_mul(here_audio) != kit_audio, 'the made-up .mul has audio')
    packed, repacked = I.cdrm_encode(RAW), I.cdrm_encode(RAW, block=60000, level=1)
    check(I.cdrm_md5(repacked) == md5(RAW) == I.cdrm_md5(RAW) and repacked != packed, 'the md5 of what is packed, block by block')
    want = {'a.drm': packed, 'b.mul': kit_audio, 'c.txt': b'plain', 'd.bin': b'exact part'}
    here = dict(want, **{'a.drm': repacked, 'b.mul': here_audio})
    files = [dict(rel=r, md5=md5(b), size=len(b), mode='plain', aux=[], dlc='dlc1', patch='p/' + r, source=dict(archive='pack10.000')) for r, b in want.items()]
    files[0].update(mode='cdrm', raw_md5=md5(RAW)); files[1]['audio'] = dict(kind='mul', muted_md5=md5(AF.mute_mul(kit_audio)))
    files[3]['fallback'] = dict(needs=['TitleUpdate.000'], md5=md5(b'own part!!'))
    man = dict(format=4, build='SAME NAME', files=files, exe=dict(rel='tru.exe', md5=md5(b'exe')))
    ident = I.build_id(man)

    def changed(**new):
        m = copy.deepcopy(man); f = m['files'][new.pop('n', 0)]; f.update(new); return m

    same = dict(changed(patch='q', aux=['swaptyp'], source=None), build='another name', build_id='x', files=changed(md5='packed otherwise')['files'][::-1])
    check(I.build_id(same) == ident, 'the same id for other patches, sources, order, name and packing')
    check(len({ident, I.build_id(changed(raw_md5='0')), I.build_id(changed(n=2, md5='0')), I.build_id(changed(n=2, rel='x')),
               I.build_id(dict(man, exe=dict(md5='0'))), I.build_id(dict(man, files=files[1:])), I.build_id(dict(man, lang_variants={}, exe=None))}) == 7,
          'another id for other content, another path, another tru.exe, a file less')
    check(I.build_id(dict(man, lang_variants=dict(rows=80))) != ident and len(I.language_list()) == 80, 'the language files are part of it')

    with tempfile.TemporaryDirectory() as g:
        mods = os.path.join(g, 'mods'); write(mods, here)
        rec = dict(build='SAME NAME', files={r: md5(b) for r, b in here.items()}, extra={'tru.exe': md5(b'exe')}, equivalent=['a.drm'], audio_reencoded=['b.mul'])
        new = dict(rec, build_id=ident)

        def old(r=None, m=man, **more): return I.record_is_kit(g, dict(r or rec, **more), m)

        check(old(new) and old(new, dict(man, build='renamed')) and not old(new, changed(raw_md5='0')), 'a record with an id: the id decides, not the name')
        check(old() and not I.other_files(g, rec, man), 'without an id: packed otherwise + audio encoded here = the same build')
        check(not old(m=dict(man, build='renamed')), 'without an id: another name is another build')
        for what, m in (('a packed file with other content', changed(raw_md5='0')), ('a plain file', changed(n=2, md5='0')),
                        ('a .mul with another container', changed(n=1, audio=dict(kind='mul', muted_md5='0'))), ('tru.exe', dict(man, exe=dict(md5='0'))),
                        ('a file more', dict(man, files=files + [dict(files[2], rel='new.txt')])), ('a file less', dict(man, files=files[1:]))):
            check(not old(m=m) and len(I.other_files(g, rec, m)) == 1, 'without an id: %s -> another build (%s)' % (what, I.other_files(g, rec, m)))
        check(old(m=dict(man, files=files + [dict(files[2], rel='new.txt', dlc='dlc2')]), dlc1_only=True), 'without an id: DLC 1 only, the DLC 2 file is no difference')
        check(old(m=dict(man, files=files + [dict(files[2], rel='new.drm', source=dict(archive='pack2.000'))])), 'without an id: nor is the file of a costume pack the player lacks')
        check(not old(audio_reencoded=[]), 'without an id: other audio the record does not explain is another file')
        check(I.record_is_kit(g, None, man) is False and I.record_is_kit(g, {}, man) is False, 'no record: not installed')
        I.note_id(g, rec, man)
        with open(os.path.join(g, I.RECORD)) as fh: check(json.load(fh)['build_id'] == ident == rec.pop('build_id'), 'the id goes into the old record')

        def taken(name, r, m, packs=()): return {k: v['st'] for k, v in I.reuse_present(g, m, r, os.path.join(g, name), m['files'], packs, {}).items()}

        every = {'a.drm': 'equivalent', 'b.mul': 'audio', 'c.txt': 'exact', 'd.bin': 'exact'}
        check(taken('s1', new, man) == every, 'taken over: every file of the same id')
        check(taken('s2', rec, man) == every, 'taken over without an id: every file by its content')
        other = changed(raw_md5='0'); other['files'][2]['md5'] = md5(b'PLAIN')
        for n, r in (('s3', rec), ('s4', new)):
            check(taken(n, r, other) == {k: every[k] for k in ('b.mul', 'd.bin')}, 'another kit of the same name (%s): only its unchanged files' % n)
        write(mods, {'d.bin': b'own part!!'}); fell = dict(new, files=dict(new['files'], **{'d.bin': md5(b'own part!!')}), fallback=['d.bin'])
        check(taken('s5', fell, man)['d.bin'] == 'fallback' and 'd.bin' not in taken('s6', fell, man, ('TitleUpdate.000',)),
              'a fallback is taken over only while its optional file is missing')
        without = dict(man, files=[{k: v for k, v in f.items() if k != 'fallback'} for f in man['files']])
        check('d.bin' not in taken('no_fallback', fell, without), 'a recorded fallback the kit does not know is built again, no crash')

        for ids, m, want_rels in ((True, man, set(every)), (True, other, None), (False, man, set(every)), (False, other, {'b.mul', 'd.bin'})):
            stage = os.path.join(g, 'mods.new_%d' % len(os.listdir(g))); write(stage, here)
            I.open_journal(stage, man).close(); p = os.path.join(stage, I.JOURNAL)
            if not ids:
                with open(p, 'w') as fh: fh.write(json.dumps(dict(build='SAME NAME')) + '\n')
            with open(p, 'a') as fh: fh.writelines(json.dumps(dict(rel=r, h=md5(b), st=every[r])) + '\n' for r, b in here.items())
            d, done = I.resume_stage(g, m)
            check((None if d is None else set(done)) == want_rels, 'a stopped install, journal %s id, %s kit: %s' % (
                'with' if ids else 'without', 'the same' if m is man else 'another', sorted(done) if d else 'not used'))
            os.remove(p)
    print('%d checks failed' % len(fails) if fails else 'all checks passed')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
