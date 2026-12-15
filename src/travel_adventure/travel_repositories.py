"""Persistence for scheduled offers, passengers, stages and progress."""

class DepartureRepository:
    def is_offer(self, conn, pid):
        return conn.execute('SELECT departure_id FROM departures WHERE offer_package_id = ?', (pid,)).one()

    def destination_status(self, conn, destination_id):
        return conn.execute('SELECT status FROM destinations WHERE destination_id = ?', (destination_id,)).one()

    def date_exists(self, conn, pid, start):
        return conn.execute('SELECT d.departure_id FROM departures d JOIN tour_packages p ON p.package_id=d.offer_package_id WHERE d.template_package_id=? AND p.start_date=?', (pid, str(start))).one()

    def add(self, conn, pid, offer_id):
        return conn.execute('INSERT INTO departures (template_package_id, offer_package_id) VALUES (?, ?)', (pid, offer_id))


class PassengerRepository:
    def lock_booking(self, conn, pid):
        sql = 'SELECT booking_id FROM passengers WHERE passenger_id=?'
        return conn.execute(sql + (' FOR UPDATE' if conn.engine == 'mysql' else ''), (pid,)).one()

    def list_by_booking(self, conn, bid):
        return conn.execute('SELECT passenger_id, name FROM passengers WHERE booking_id=? ORDER BY passenger_id', (bid,)).all()

    def add(self, conn, booking_id, name):
        conn.execute("INSERT INTO passengers (booking_id, name) VALUES (?, ?)", (booking_id, name))


class StageRepository:
    def list_by_booking(self, conn, bid):
        return conn.execute('SELECT stop_order, destination_name, stay_days FROM booking_stages WHERE booking_id=? ORDER BY stop_order', (bid,)).all()

    def exists(self, conn, bid, order):
        return conn.execute('SELECT stop_order FROM booking_stages WHERE booking_id=? AND stop_order=?', (bid, order)).one()

    def count(self, conn, bid):
        return conn.execute('SELECT COUNT(*) AS n FROM booking_stages WHERE booking_id=?', (bid,)).one()

    def add(self, conn, booking_id, stop):
        conn.execute("INSERT INTO booking_stages (booking_id, stop_order, destination_name, stay_days) VALUES (?, ?, ?, ?)", (booking_id, stop.stop_order, stop.destination_name, stop.stay_days))


class ProgressRepository:
    def list_by_booking(self, conn, bid):
        return conn.execute('SELECT passenger_id, stop_order, status, changed_at, admin_id FROM travel_progress WHERE booking_id=? ORDER BY progress_id', (bid,)).all()

    def list_by_passenger(self, conn, pid):
        return conn.execute('SELECT stop_order,status FROM travel_progress WHERE passenger_id=? ORDER BY progress_id', (pid,)).all()

    def add(self, conn, pid, bid, order, status, changed_at, admin_id):
        return conn.execute('INSERT INTO travel_progress (passenger_id,booking_id,stop_order,status,changed_at,admin_id) VALUES (?,?,?,?,?,?)', (pid,bid,order,status,changed_at,admin_id))


class TravelReportRepository:
    def list_bookings(self, conn, pid, start, end, status):
        sql = ('SELECT b.booking_id,b.people_count,b.status,p.start_date,p.end_date FROM bookings b JOIN tour_packages p ON p.package_id=b.package_id WHERE (p.package_id=? OR p.package_id IN (SELECT offer_package_id FROM departures WHERE template_package_id=?)) AND p.start_date>=? AND p.start_date<=?')
        params = [pid,pid,str(start),str(end)]
        if status is not None:
            sql += ' AND b.status=?'; params.append(status.value)
        return conn.execute(sql, params).all()

