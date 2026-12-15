from test_system import BaseCase, GOOD_PASSWORD, ADMIN_PASSWORD
from travel_adventure import validators as v
from travel_adventure.models import TravelStageStatus
from travel_adventure.exceptions import ValidationError, BusinessRuleError, PermissionDeniedError
from travel_adventure.data.database import Database
from travel_adventure.app import build_services
from datetime import date, timedelta

class UpgradeTests(BaseCase):
    def test_validation(self):
        for name in ('Ana123', 'Ana@', '😀', '\tAna', 'Ana\u200b', 123):
            with self.assertRaises(ValidationError): v.clean_person_name(name)
        self.assertEqual(v.clean_person_name('María-José O’Connor'), 'María-José O’Connor')
        for email in ('a@@gmail.com', 'a..b@gmail.com', 'a@gmail', 'a b@gmail.com', 'a@gmail.com\n'):
            with self.assertRaises(ValidationError): v.clean_email(email)
        self.assertEqual(v.clean_email('Ana+viaje@GMAIL.COM'), 'ana+viaje@gmail.com')

    def test_departure_and_progress_persist(self):
        pkg = self.make_package()
        start = date.today()+timedelta(days=60)
        offer = self.s.travel.create_departure(pkg.package_id,start,start+timedelta(days=7),5)
        self.client_login()
        with self.assertRaises(ValidationError): self.s.bookings.make_booking(offer.package_id,2,['Ana'])
        booking = self.s.bookings.make_booking(offer.package_id,2,['Ana','Pedro'])
        self.assertEqual(self.s.packages.get_public(offer.package_id).available_slots,3)
        self.assertEqual(self.s.packages.get_public(pkg.package_id).available_slots,3)
        passengers, stages, events = self.s.travel.history(booking.booking_id)
        self.assertEqual(len(passengers),2)
        self.assertEqual(len(stages),2)
        pid=passengers[0]['passenger_id']
        with self.assertRaises(PermissionDeniedError): self.s.travel.advance(pid,1,TravelStageStatus.IN_PROGRESS)
        self.client_login('other@mail.com','Otra')
        with self.assertRaises(PermissionDeniedError): self.s.travel.history(booking.booking_id)
        self.s.auth.logout(); self.s.auth.login('admin@viajes.cl',ADMIN_PASSWORD)
        with self.assertRaises(BusinessRuleError): self.s.travel.advance(pid,1,TravelStageStatus.IN_PROGRESS)
        with Database(self.settings).transaction() as conn:
            conn.execute('UPDATE tour_packages SET start_date=? WHERE package_id=?',(str(date.today()),offer.package_id))
        with self.assertRaises(BusinessRuleError): self.s.travel.advance(pid,2,TravelStageStatus.IN_PROGRESS)
        self.s.travel.advance(pid,1,TravelStageStatus.IN_PROGRESS)
        self.s.travel.advance(pid,1,TravelStageStatus.COMPLETED)
        fresh=build_services(self.settings)
        fresh.auth.login('ana@mail.com',GOOD_PASSWORD)
        self.assertEqual(len(fresh.travel.history(booking.booking_id)[2]),2)
