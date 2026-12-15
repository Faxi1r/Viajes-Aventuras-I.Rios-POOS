"""Concurrent integration tests; each worker owns its session and connection."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import date, timedelta
from test_system import BaseCase, GOOD_PASSWORD, ADMIN_PASSWORD
from travel_adventure.app import build_services
from travel_adventure.data.database import Database
from travel_adventure.exceptions import BusinessRuleError, AuthenticationError, AccountLockedError
from travel_adventure.models import TravelStageStatus

class ConcurrencyTests(BaseCase):
    def race(self, actions):
        barrier = Barrier(len(actions), timeout=15)
        def worker(action):
            barrier.wait()
            try:
                action()
                return True
            except BusinessRuleError:
                return False
        with ThreadPoolExecutor(max_workers=len(actions)) as pool:
            return list(pool.map(worker, actions))

    def clients(self, n):
        result = []
        for i in range(n):
            s = build_services(self.settings, create_tables=False)
            email = f'client{i}@mail.com'
            s.auth.register_user('Ana', email, GOOD_PASSWORD)
            s.auth.login(email, GOOD_PASSWORD)
            result.append(s)
        return result

    def admins(self, n):
        result = []
        for _ in range(n):
            s = build_services(self.settings, create_tables=False)
            s.auth.login('admin@viajes.cl', ADMIN_PASSWORD)
            result.append(s)
        return result

    def test_last_seats(self):
        pkg = self.make_package(slots=3)
        clients = self.clients(6)
        results = self.race([lambda s=s: s.bookings.make_booking(pkg.package_id, 2, ['Ana','Pedro']) for s in clients])
        self.assertEqual(sum(results), 1)
        with Database(self.settings).transaction() as c:
            self.assertEqual(c.execute('SELECT available_slots FROM tour_packages').one()['available_slots'], 1)
            self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM passengers').one()['n'], 2)
            self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM bookings').one()['n'], 1)

    def test_double_cancel(self):
        pkg = self.make_package()
        client = self.clients(1)[0]
        b = client.bookings.make_booking(pkg.package_id, 2, ['Ana','Pedro'])
        self.assertEqual(sum(self.race([lambda s=s: s.bookings.cancel_booking(b.booking_id) for s in self.admins(5)])), 1)
        with Database(self.settings).transaction() as c:
            self.assertEqual(c.execute('SELECT available_slots FROM tour_packages').one()['available_slots'], 3)

    def test_duplicate_departure(self):
        pkg = self.make_package()
        start = date.today()+timedelta(days=60)
        self.assertEqual(sum(self.race([lambda s=s: s.travel.create_departure(pkg.package_id,start,start+timedelta(days=7),5) for s in self.admins(4)])), 1)
        with Database(self.settings).transaction() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM departures').one()['n'], 1)

    def test_duplicate_progress(self):
        pkg = self.make_package()
        client = self.clients(1)[0]
        b = client.bookings.make_booking(pkg.package_id,1,['Ana'])
        pid = client.travel.history(b.booking_id)[0][0]['passenger_id']
        with Database(self.settings).transaction() as c:
            c.execute('UPDATE tour_packages SET start_date=? WHERE package_id=?',(str(date.today()),pkg.package_id))
        self.assertEqual(sum(self.race([lambda s=s: s.travel.advance(pid,1,TravelStageStatus.IN_PROGRESS) for s in self.admins(4)])),1)
        self.assertEqual(len(client.travel.history(b.booking_id)[2]),1)

    def test_concurrent_failed_login(self):
        self.clients(1)
        services = [build_services(self.settings, create_tables=False) for _ in range(5)]
        def fail(s):
            try: s.auth.login('client0@mail.com','Wrong123')
            except (AuthenticationError, AccountLockedError): return
            self.fail('Invalid password accepted')
        self.race([lambda s=s: fail(s) for s in services])
        with Database(self.settings).transaction() as c:
            row = c.execute('SELECT failed_attempts,is_locked FROM users WHERE email=?',('client0@mail.com',)).one()
            self.assertEqual(row['failed_attempts'],3)
            self.assertTrue(row['is_locked'])

    def test_duplicate_registration(self):
        services = [build_services(self.settings, create_tables=False) for _ in range(5)]
        self.assertEqual(sum(self.race([lambda s=s: s.auth.register_user('Ana','same@mail.com',GOOD_PASSWORD) for s in services])),1)
        with Database(self.settings).transaction() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM users').one()['n'],1)

    def test_rollback_passenger_failure(self):
        from unittest.mock import patch
        from travel_adventure.exceptions import DatabaseError
        pkg = self.make_package()
        client = self.clients(1)[0]
        with patch.object(client.bookings.passengers,'add',side_effect=DatabaseError('test')):
            with self.assertRaises(DatabaseError):
                client.bookings.make_booking(pkg.package_id,2,['Ana','Pedro'])
        with Database(self.settings).transaction() as c:
            self.assertEqual(c.execute('SELECT available_slots FROM tour_packages').one()['available_slots'],3)
            for table in ('bookings','passengers','booking_stages'):
                self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM '+table).one()['n'],0)
