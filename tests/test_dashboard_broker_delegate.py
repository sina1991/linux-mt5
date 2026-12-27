import json
import socket
import unittest
from linux_mt5.dashboard.__main__ import LocalServer


class BrokerDelegate(unittest.TestCase):
    def test_isolated_actor_scope_and_no_trading(self):
        writes = []
        data = dict(accounts=[dict(number='1',kind='broker'),dict(number='local:2',kind='internal')],
                    slots={'yellow:1:prop':{'number':'1'},'yellow:1:personal':{'number':'local:2'}},
                    revision=9, execution={'runs':{'secret':'ticket'}}, profile_plan={})
        origin='https://dashboard.example.test'
        def writer(request):
            writes.append(request['action'])
            return {'ok':True}
        listener, peer=socket.socketpair()
        with listener, peer, LocalServer(None, {'/api/status':lambda:{}, '/api/accounts':lambda:data},
                  writer, listener=listener,owner='owner',shared_origin=origin,account_delegates=('delegate',)) as server:
            def call(path, actors, payload=None, origin_header=origin, subject='owner'):
                body=json.dumps(payload).encode() if payload is not None else b''
                method='POST' if payload is not None else 'GET'
                head=f'{method} {path} HTTP/1.0\r\nHost: localhost\r\nX-MT5-Subject: {subject}\r\n'
                for actor in actors:
                    head+=f'X-MT5-Actor: {actor}\r\n'
                if body:
                    head+=f'Origin: {origin_header}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n'
                client, accepted=socket.socketpair()
                with client, accepted:
                    client.sendall((head+'\r\n').encode()+body)
                    server.finish_request(accepted,None)
                    accepted.shutdown(socket.SHUT_WR)
                    with client.makefile('rb') as reply:
                        raw=reply.read()
                return int(raw.split()[1]),raw.split(b'\r\n\r\n',1)[1]
            for actor,scope in [('owner','owner'),('delegate','broker'),('other','none')]:
                code,body=call('/api/status',[actor])
                self.assertEqual(code,200)
                self.assertEqual(json.loads(body)['data']['account_management_scope'],scope)
            code,body=call('/api/accounts',['delegate'])
            self.assertEqual(code,200)
            result=json.loads(body)['data']
            self.assertEqual(result['accounts'],[{'number':'1','kind':'broker'}])
            self.assertNotIn('execution',result)
            self.assertNotIn('profile_plan',result)
            self.assertEqual(list(result['slots']),['yellow:1:prop'])
            self.assertIn('execution',json.loads(call('/api/accounts',['owner'])[1])['data'])
            for actors in (['other'],[],['delegate','delegate'],['delegate','owner']):
                self.assertEqual(call('/api/accounts',actors)[0],403)
            for request in [{'action':'engine-launch'},{'action':'engine-stop'},{'action':'terminal-start'},
                            {'action':'terminal-release'},{'action':'assign'},{'action':'create'},
                            {'action':'add','Server':'mt5-linux'},{'action':'add','Server':' MT5-Linux '},
                            {'action':'remove','number':'local:2','expected':{'Server':'Broker'}}]:
                self.assertEqual(call('/api/accounts',['delegate'],request)[0],403)
            self.assertEqual(call('/api/accounts',['delegate'],{'action':'add','Server':'Broker'},'https://evil.example')[0],403)
            self.assertEqual(call('/api/accounts',['delegate'],{'action':'add','Server':'Broker'},subject='other')[0],403)
            self.assertEqual(writes,[])
            self.assertEqual(call('/api/accounts',['delegate'],{'action':'add','Server':'Broker'})[0],200)
            self.assertEqual(call('/api/accounts',['delegate'],{'action':'edit','number':'1','expected':{'Server':'Broker'}})[0],200)
            self.assertEqual(call('/api/accounts',['owner'],{'action':'engine-launch'})[0],200)
            self.assertEqual(call('/api/accounts',['delegate'],{'action':'terminal-connect'})[0],200)
            self.assertEqual(call('/api/accounts',['delegate'],{'action':'terminal-release-job'})[0],200)
            self.assertEqual(writes,['add','edit','engine-launch','terminal-connect','terminal-release-job'])
