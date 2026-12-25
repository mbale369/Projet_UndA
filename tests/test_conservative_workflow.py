import isolation
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from unda import bridge, core


class ConservativeWorkflowTests(unittest.TestCase):
    def test_archive_current_records_archived_location(self):
        from unda import results
        with tempfile.TemporaryDirectory() as d:
            face=Path(d)/'02_FACE_A'
            current=face/'GRAVURE_ADAPTATIVE'
            current.mkdir(parents=True)
            core.save(current/'unda-publication.json',dict(session='sess'))
            destination=results.archive_current(face,'sess')
            marker=core.read(destination/'unda-publication.json')
            self.assertEqual(marker['archived_to'],str(destination))
            self.assertIn('archived_at_utc',marker)

    def test_refused_scan_evidence_is_saved_with_reference(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            points=[bridge.scans.Point(float(x),float(y),0.0) for x in range(5) for y in range(5)]
            values={(p.x,p.y):p.z for p in points}
            values[(2.0,2.0)]=-0.09
            quality={'status':'FAIL','worst_nodes':[]}
            prepared={'raw_quality':quality,'quality':{'status':'WARN'},
                      'repair':{'status':'APPLIED_CONSERVATIVE_LOW_OUTLIERS',
                                'nodes':[{'x':2.0,'y':2.0,'delta_mm':0.09}]},
                      'points':{p:-0.0 if p!=(2.0,2.0) else 0.09 for p in values},
                      'repaired':True}
            control=bridge.save_refused_evidence(folder,'RAW.ngc',points,{(2.0,2.0):-0.09},quality,prepared)
            self.assertEqual(control['conservative_repair']['status'],'APPLIED_CONSERVATIVE_LOW_OUTLIERS')
            self.assertEqual(len(control['conservative_repair']['nodes']),1)
            evidence=list(folder.glob('mesures/refuse-*/releve-brut.xyz'))
            self.assertEqual(len(evidence),1)
            self.assertTrue((evidence[0].parent/'releve-reference-prudente.xyz').is_file())
            self.assertTrue((evidence[0].parent/'controle.json').is_file())
            self.assertEqual(len(control['points']),25)
