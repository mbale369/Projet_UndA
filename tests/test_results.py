import isolation
import tempfile
import unittest
from pathlib import Path
from unda import results

class PublishTests(unittest.TestCase):
    def test_replace_archive_and_reject_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            board=root/'workflow'/'PCB'
            raw=root/'session'/'PCB'/'02_FACE_A'/'A_RAW.ngc'
            face=board/raw.parent.name
            for path in (face,raw.parent):
                path.mkdir(parents=True)
                (path/raw.name).write_text('raw')
                (path/'PROFIL_GRAVURE_ADAPTATIVE.json').write_text('{}')
            generated=raw.parent/'GRAVURE_ADAPTATIVE'
            generated.mkdir()
            measures=root/'measures'
            measures.mkdir()
            (measures/'releve.xyz').write_text('0 0 0')
            (generated/'corrected.gcode').write_text('first')
            current=results.publish(board,raw,'first',measures,{'output_sha256':'test'})
            (generated/'corrected.gcode').write_text('second')
            results.publish(board,raw,'second',measures,{'output_sha256':'test'})
            self.assertEqual((current/'corrected.gcode').read_text(),'second')
            self.assertEqual(next((face/'archives').rglob('corrected.gcode')).read_text(),'first')
            with self.assertRaises(ValueError):
                results.archive_current(face,'first')
            (face/raw.name).write_text('different')
            with self.assertRaises(ValueError):
                results.publish(board,raw,'third',measures,{'output_sha256':'test'})
            self.assertEqual((current/'corrected.gcode').read_text(),'second')
            backup=results.archive_current(face,'second')
            self.assertFalse(current.exists())
            self.assertEqual((backup/'PALPAGES/releve.xyz').read_text(),'0 0 0')

    def test_finish_matches_published_file_and_digest(self):
        from unda import bridge, core
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            face=folder/'face'
            current=face/'GRAVURE_ADAPTATIVE'
            current.mkdir(parents=True)
            corrected=current/'copper.gcode'
            corrected.write_text('verified')
            core.save(current/'unda-publication.json',dict(
                session=folder.name,copper_file=corrected.name,copper_sha256=core.digest(corrected)))
            core.save(folder/'publication-one.json',dict(path=str(current)))
            for other in (face/'setup.ngc',current/'old.gcode'):
                core.save(folder/'fin-ugs-other.json',dict(path=str(other)))
                self.assertFalse(bridge.archive_finished(folder,lambda _:None))
                self.assertTrue(corrected.exists())
            core.save(folder/'fin-ugs-good.json',dict(path=str(corrected)))
            self.assertTrue(bridge.archive_finished(folder,lambda _:None))
            self.assertFalse(current.exists())
            self.assertEqual(next((face/'archives').rglob('copper.gcode')).read_text(),'verified')

    def test_finish_keeps_publication_path_and_records_archive(self):
        from unda import bridge, core
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/'session'
            face=Path(d)/'workflow'/'PCB'/'02_FACE_A'
            face.mkdir(parents=True)
            folder.mkdir(parents=True)
            current=face/'GRAVURE_ADAPTATIVE'
            current.mkdir()
            corrected=current/'copper.gcode'
            corrected.write_text('verified')
            core.save(current/'unda-publication.json',dict(
                session=folder.name,copper_file=corrected.name,copper_sha256=core.digest(corrected)))
            core.save(folder/'publication.json',dict(path=str(current),destination=str(current),archive=None))
            core.save(folder/'publication-one.json',dict(path=str(current)))
            core.save(folder/'fin-ugs-one.json',dict(path=str(corrected)))
            self.assertTrue(bridge.archive_finished(folder,lambda _:None))
            info=core.read(folder/'publication.json')
            self.assertEqual(info['path'],str(current))
            self.assertTrue(Path(info['archive']).is_dir())
            self.assertEqual(Path(info['archive']).parent.name,'GRAVURE_ADAPTATIVE')
            archived=core.read(Path(info['archive'])/'unda-publication.json')
            self.assertEqual(archived['archived_to'],info['archive'])

    def test_raw_in_documents_matches_only_the_verified_face(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            paths=[root/base/'PCB'/'04_FACE_B'/'B_RAW.ngc' for base in ('session','Documents')]
            raw,opened=paths
            for path in paths:
                path.parent.mkdir(parents=True)
                path.write_text('verified raw')
                (path.parent/'PROFIL_GRAVURE_ADAPTATIVE.json').write_text('{}')
            self.assertEqual(results.match_loaded(opened,{raw:{}}),(raw,opened.parent.parent))
            opened.write_text('edited raw')
            self.assertEqual(results.match_loaded(opened,{raw:{}}),(None,None))
