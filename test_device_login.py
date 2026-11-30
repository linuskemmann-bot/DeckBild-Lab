import unittest
from device_login import DeviceLogin,DEVICE_URL,TOKEN_URL,VERIFY_URL,GRANT

class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.calls=[]
        self.responses=[{'device_code':'x'*40,'user_code':'ABCD-EFGH','verification_uri':VERIFY_URL,'expires_in':900,'interval':5}]
        def request(url,fields):
            self.calls.append((url,fields))
            r=self.responses.pop(0)
            if isinstance(r,Exception):raise r
            return r
        self.login=DeviceLogin('Iv1_test123',123,request,lambda:self.now)

    def test_device_code_only_and_repository_restriction(self):
        status=self.login.start()
        self.assertEqual(status['user_code'],'ABCD-EFGH')
        self.assertEqual(status['verification_uri'],VERIFY_URL)
        self.assertNotIn('device_code',status)
        self.assertNotIn('access_token',status)
        self.assertEqual(self.calls,[(DEVICE_URL,{'client_id':'Iv1_test123'})])
        self.assertIsNone(self.login.poll())
        self.now+=5
        self.responses.append({'access_token':'ghu_'+'a'*36,'scope':'','token_type':'bearer'})
        self.assertEqual(self.login.poll(),'ghu_'+'a'*36)
        self.assertEqual(self.calls[-1],(TOKEN_URL,{'client_id':'Iv1_test123','device_code':'x'*40,'grant_type':GRANT,'repository_id':'123'}))
        self.assertEqual(self.login.status()['state'],'authorized')
        self.assertIsNone(self.login.status()['user_code'])

    def test_pending_slowdown_and_transient_network(self):
        self.login.start();self.now+=5
        self.responses.extend([{'error':'authorization_pending'},{'error':'slow_down','interval':15},TimeoutError(),{'error':'access_denied'}])
        self.assertIsNone(self.login.poll())
        self.now+=5;self.login.poll()
        self.now+=14;self.login.poll();self.assertEqual(len(self.calls),3)
        self.now+=1;self.login.poll();self.assertEqual(len(self.calls),4)
        self.now+=14;self.login.poll();self.assertEqual(len(self.calls),4)
        self.now+=1;self.login.poll();self.assertEqual(self.login.status()['state'],'denied')

    def test_cancel_and_expiry_stop_polling(self):
        self.login.start();self.login.cancel();self.now+=5
        self.assertIsNone(self.login.poll());self.assertEqual(len(self.calls),1)
        self.responses.append({'device_code':'x'*40,'user_code':'ABCD-EFGH','verification_uri':VERIFY_URL,'expires_in':10,'interval':5})
        self.login.start();self.now+=10
        self.assertIsNone(self.login.poll());self.assertEqual(self.login.status()['state'],'expired')
        self.assertEqual(len(self.calls),2)

    def test_no_oauth_repo_scope_or_expiring_token(self):
        for result,expected in [
            ({'access_token':'gho_'+'a'*36,'scope':'repo','token_type':'bearer'},'invalid_response'),
            ({'access_token':'ghu_'+'a'*36,'scope':'repo','token_type':'bearer'},'invalid_response'),
            ({'access_token':'ghu_'+'a'*36,'scope':'','token_type':'bearer','expires_in':28800,'refresh_token':'not-stored'},'expiring_token_unsupported')]:
            self.login.start();self.now+=5
            self.responses.append(result);self.assertIsNone(self.login.poll())
            self.assertEqual(self.login.status()['state'],expected)
            self.responses.append({'device_code':'x'*40,'user_code':'ABCD-EFGH','verification_uri':VERIFY_URL,'expires_in':900,'interval':5})

    def test_untrusted_verification_url_refused(self):
        self.responses[0]['verification_uri']='https://example.invalid'
        self.assertEqual(self.login.start()['state'],'invalid_response')
        self.assertIsNone(self.login.status()['verification_uri'])

    def test_duplicate_start_does_not_create_new_code(self):
        self.login.start();self.login.start()
        self.assertEqual(len(self.calls),1)

if __name__=='__main__':unittest.main()
