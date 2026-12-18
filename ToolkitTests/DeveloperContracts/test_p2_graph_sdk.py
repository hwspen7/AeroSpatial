"""Local, cross-language test against a separately installed SDK."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
import unittest

from aerospatial_tools.graph_sdk import Graph, GraphError, Port, Stamp


MANIFEST = ('AeroSpatialGraph 1\nsource 1 2 6 3 6 17 1\n'
            'node first ingress 1 0 0\nnode second relay 2 0 1 first\n')
PORT = Port(6,3,6,17,1)
BINDINGS = [('ingress',1,1,PORT),('relay',2,2,PORT)]


def stamp(sequence):
    time=10000+sequence
    return Stamp(1,2,sequence,time,time,time+100,1)


@unittest.skipUnless(os.environ.get('AEROSPATIAL_SDK'), 'requires installed shared SDK')
class GraphBridgeTests(unittest.TestCase):
    def graph(self, manifest=MANIFEST, bindings=BINDINGS):
        return Graph(os.environ['AEROSPATIAL_SDK'],manifest,bindings,deadline_ns=10**9)

    def test_exact_contract_historical_separation_and_retry(self):
        with self.graph() as graph:
            self.assertIsNone(graph.read('second'))
            graph.push(stamp(1),PORT,[10,20,30])
            self.assertEqual(graph.read('second'),(stamp(1),PORT,(10,20,30),stamp(1).mapped_ns))
            for bad in (replace(PORT,frame_id=18),replace(PORT,unit=3),replace(PORT,version=2)):
                with self.assertRaises(GraphError):
                    graph.push(stamp(2),bad,[1,2,3])
                self.assertIsNone(graph.read('second'))
                self.assertEqual(graph.read('second',historical=True)[0].sequence,1)
            with self.assertRaises(GraphError):
                graph.push(stamp(2),PORT,[1,float('nan'),3])
            graph.push(stamp(2),PORT,[1,2,3])
            self.assertEqual(graph.read('second')[0],stamp(2))
            with self.assertRaises(ValueError):
                graph.push(replace(stamp(3),sequence=2**64),PORT,[1,2,3])
        graph.close()
        with self.assertRaisesRegex(RuntimeError,'closed'):
            graph.read('second')

    def test_contract_does_not_convert_or_load_unregistered_implementation(self):
        for manifest,registry in ((MANIFEST+'\0',BINDINGS),
                                  (MANIFEST.replace('relay 2','relay 3'),BINDINGS),
                                  (MANIFEST,[*BINDINGS,BINDINGS[0]]),
                                  (MANIFEST,[BINDINGS[0],('relay',2,2,replace(PORT,frame_id=19))]),
                                  (MANIFEST,[BINDINGS[0],('relay',2,9,PORT)])):
            with self.subTest(registry=registry), self.assertRaises(GraphError):
                self.graph(manifest,registry)

    def test_four_simultaneous_independent_instances(self):
        def replay(i):
            with self.graph() as graph:
                for n in range(1,129):
                    graph.push(stamp(n),PORT,[i,n,i+n])
                    self.assertEqual(graph.read('second')[2],(i,n,i+n))
                return graph.read('second')[0].sequence
        with ThreadPoolExecutor(max_workers=4) as tasks:
            self.assertEqual(list(tasks.map(replay,range(4))),[128]*4)
