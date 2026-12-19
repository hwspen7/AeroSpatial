"""Public corpus admission distinguishes complete independent timing from usable subsets."""
import io
from pathlib import Path
import runpy
import tarfile
import unittest

SCRIPT=Path(__file__).resolve().parents[2]/'Scripts/Validation/check-public-stereo-corpus.py'


def fixture(*, right_delta=0, reference_offset=0, interior_gap=False, duplicate_track=False):
    root='fixture'
    t0=1_500_000_001
    stamps=[t0+i*50_000_000 for i in range(3)]
    stereo=[[t+right_delta if cam else t for t in stamps] for cam in (0,1)]
    refs=[t0+i*10_000_000+reference_offset for i in range(-1,12)]
    if interior_gap:
        refs=[t for t in refs if t<t0+40_000_000 or t>t0+60_000_000]
    contents={}
    for i, stream in enumerate(stereo):
        contents[f'mav0/cam{i}/data.csv']='#header\n'+''.join(f'{t},{t}.png\n' for t in stream)
        for t in stream:
            contents[f'mav0/cam{i}/data/{t}.png']=b'fixture only'
    contents['dso/gt_imu.csv']='#ref\n'+''.join(f'{t},0,0,0,1,0,0,0\n' for t in refs)
    contents['mav0/imu0/data.csv']='#imu\n'+''.join(f'{t0+i*5_000_000},0,0,0,0,0,9.81\n' for i in range(-1,22))
    contents['dso/camchain.yaml']='official calibration fixture'
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:') as tar:
        for path,value in contents.items():
            data=value.encode() if isinstance(value,str) else value
            member=tarfile.TarInfo(root+'/'+path)
            member.size=len(data)
            tar.addfile(member,io.BytesIO(data))
            if duplicate_track and path=='dso/gt_imu.csv':
                tar.addfile(member,io.BytesIO(data))
    stream.seek(0)
    return stream


class PublicCorpusIntake(unittest.TestCase):
    def scan(self,**options):
        intake=runpy.run_path(str(SCRIPT))['inventory']
        with tarfile.open(fileobj=fixture(**options),mode='r:') as archive:
            return intake(archive,'fixture')

    def test_exact_full_independent_coverage_is_a_preflight_only(self):
        outcome=self.scan()
        self.assertEqual(outcome['stereo_frames'],3)
        self.assertEqual(outcome['independently_bracketed_frames'],3)
        self.assertTrue(outcome['complete_independent_reference'])
        self.assertFalse(outcome['trajectory_qualified'])

    def test_finite_head_and_inside_reference_gaps_are_counted(self):
        offset=self.scan(reference_offset=35_000_000)
        self.assertEqual((offset['missing_reference_head'],offset['independently_bracketed_frames']),(1,2))
        inside=self.scan(interior_gap=True)
        self.assertEqual((inside['oversized_reference_brackets'],inside['independently_bracketed_frames']),(1,2))
        for sample in (offset,inside):
            self.assertFalse(sample['complete_independent_reference'])

    def test_disagreeing_stereo_or_duplicate_metadata_cannot_be_admitted(self):
        with self.assertRaisesRegex(ValueError,'stereo'):
            self.scan(right_delta=1)
        with self.assertRaisesRegex(ValueError,'duplicate'):
            self.scan(duplicate_track=True)
