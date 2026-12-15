"""Run concurrency and travel integration cases on disposable MySQL schemas.
Requires MYSQL_TEST_* environment variables and a local test-only account.
"""
import os, sys, tempfile, unittest, uuid
from pathlib import Path
from dataclasses import replace
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'),str(ROOT/'tests')]
import mysql.connector
import test_system
from test_concurrency import ConcurrencyTests
from test_travel_upgrade import UpgradeTests
from travel_adventure.config import Settings

host = os.environ.get('MYSQL_TEST_HOST','127.0.0.1')
port = int(os.environ.get('MYSQL_TEST_PORT','3306'))
user = os.environ['MYSQL_TEST_USER']
password = os.environ['MYSQL_TEST_PASSWORD']
if user.lower() == 'root' or not password:
    raise SystemExit('Use a dedicated test account, not root.')

def connect():
    return mysql.connector.connect(host=host,port=port,user=user,password=password,connection_timeout=10)

original_setup = test_system.BaseCase.setUp
original_teardown = test_system.BaseCase.tearDown

def setup(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.addCleanup(self.tmp.cleanup)
    schema = 'va_test_' + uuid.uuid4().hex
    def drop():
        with connect() as db:
            with db.cursor() as cur:
                cur.execute('DROP DATABASE IF EXISTS `'+schema+'`')
    with connect() as db:
        with db.cursor() as cur:
            cur.execute('CREATE DATABASE `'+schema+'` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci')
    self.addCleanup(drop)
    from datetime import date,timedelta
    from travel_adventure.app import build_services
    self.settings = Settings('mysql',Path(self.tmp.name)/'unused.db',host,port,user,password,schema,Path(self.tmp.name)/'app.log')
    self.s = build_services(self.settings)
    self.start = (date.today()+timedelta(days=30)).isoformat()
    self.end = (date.today()+timedelta(days=37)).isoformat()

test_system.BaseCase.setUp = setup
test_system.BaseCase.tearDown = lambda self: None
suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (ConcurrencyTests,UpgradeTests))
if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
    sys.exit(1)
