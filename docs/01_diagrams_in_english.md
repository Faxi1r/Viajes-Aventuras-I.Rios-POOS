> **Documentación pendiente de sincronización:** los diagramas incluidos representan el modelo de la versión anterior. Después de estabilizar los cambios de código se actualizarán para reflejar `tour_packages.status`, los estados operativos calculados y los métodos reales de los servicios.

# 01 - The 4 diagrams, in simple English

The original diagrams were in Spanish. English copies are in `docs/diagrams_en/` (open them with draw.io):

| Original file | English copy |
|---|---|
| `01_casos_de_uso.drawio` | `diagrams_en/01_use_cases_en.drawio` |
| `02_clases.drawio` | `diagrams_en/02_classes_en.drawio` |
| `03_bpmn.drawio` | `diagrams_en/03_bpmn_en.drawio` |
| `04_modelo_fisico_bd-v2.drawio` | `diagrams_en/04_physical_db_model_en.drawio` |

The shapes and positions did not change. Only the text did.

## 1. Word list (Spanish -> English)

Use these exact words in code, SQL and documents.

| Spanish | English | | Spanish | English |
|---|---|---|---|---|
| Usuario | User | | Reserva | Booking |
| Cliente | Client | | Paquete turístico | Tour package |
| Administrador | Admin | | Destino | Destination |
| ServicioAutenticacion | AuthService | | PaqueteDestino | PackageDestination |
| ValidadorDatos | DataValidator | | cupos | slots |
| RF / RNF | FR / NFR (functional / non-functional requirement) | | CU | UC (use case) |
| id_usuario | user_id | | id_destino | destination_id |
| nombre | name | | descripcion | description |
| correo | email | | ubicacion | location |
| password_hash | password_hash | | costo_diario | daily_cost |
| rol | role (`ADMIN`, `CLIENT`) | | estado | status |
| intentos_fallidos | failed_attempts | | id_paquete | package_id |
| bloqueado | is_locked | | fecha_inicio / fecha_fin | start_date / end_date |
| id_reserva | booking_id | | cupos_totales | total_slots |
| fecha_reserva | booking_date | | cupos_disponibles | available_slots |
| cantidad_personas | people_count | | disponible | is_available |
| precio_total | total_price | | dias_estadia | stay_days |
| DISPONIBLE / INACTIVO | AVAILABLE / INACTIVE | | costo_asociado | associated_cost |
| CONFIRMADA / CANCELADA | CONFIRMED / CANCELLED | | | |

Method names: `registrar_usuario` -> `register_user`, `iniciar_sesion` -> `login`, `verificar_credenciales` -> `verify_credentials`, `hashear_contrasena` -> `hash_password`, `realizar_reserva` -> `make_booking`, `consultar_historial_reservas` -> `get_booking_history`, `gestionar_destino` -> `manage_destination`, `crear_paquete` -> `create_package`, `agregar_destino` -> `add_destination`, `definir_fechas` -> `set_dates`, `calcular_costo` -> `calculate_cost`, `consultar_disponibilidad` -> `check_availability`, `descontar_cupos` -> `take_slots`, `obtener_costo` -> `get_cost`.

> Course rule: code and SQL are in English, **messages shown to the user are in Spanish**. All of those messages are in `src/travel_adventure/messages.py` (plus the menu texts in `presentation/`).

## 2. Diagram 1 - Use cases

Actors: **User** (abstract), **Client** and **Admin** (both are Users).

| UC | What it does | Who | Requirement |
|---|---|---|---|
| UC-01 | Sign up | Client | FR-01 |
| UC-02 | Log in | User (anyone) | FR-02 |
| UC-03 | Register destination | Admin | FR-03 |
| UC-04 | Modify destination | Admin | FR-04 |
| UC-05 | Deactivate / reactivate destination | Admin | FR-05 |
| UC-06 | List available destinations | User | FR-06 |
| UC-07 | Create tour package | Admin | FR-07 |
| UC-08 | Calculate total cost | (included by UC-07 and UC-10) | FR-08 |
| UC-09 | Check package availability | User | FR-09 |
| UC-10 | Book tour package | Client | FR-10 |
| UC-11 | View booking history | Client | FR-11 |
| UC-12 | Validate data and credentials | (included by UC-01, 02, 03, 04, 07, 10) | NFR-01, NFR-02 |

Precondition: UC-03, 04, 05, 07, 10 and 11 need an active session (UC-02).

## 3. Diagram 2 - Classes

```mermaid
classDiagram
    direction TB
    class AuthService {
        -max_attempts: Integer
        -failed_attempts: Integer
        +register_user(user) Boolean
        +login(email, password) Boolean
        +verify_credentials(email, password) Boolean
        +hash_password(password) String
    }
    class DataValidator {
        +validate_user(user) Boolean
        +validate_destination(destination) Boolean
        +validate_package(package) Boolean
        +validate_booking(booking) Boolean
    }
    class User {
        <<abstract>>
        -user_id: Integer
        -name: String
        -email: String
        -password_hash: String
        -role: String
        +verify_password(password) Boolean
    }
    class Client { +make_booking(package, people) Booking
                   +get_booking_history() List~Booking~ }
    class Admin { +manage_destination(destination) Boolean
                  +create_package(package) Boolean }
    class Booking {
        -booking_id: Integer
        -booking_date: Date
        -people_count: Integer
        -total_price: Decimal
        -status: String
    }
    class TourPackage {
        -package_id: Integer
        -name: String
        -start_date: Date
        -end_date: Date
        -total_slots: Integer
        -available_slots: Integer
        -total_price: Decimal
        -is_available: Boolean
    }
    class Destination {
        -destination_id: Integer
        -name: String
        -location: String
        -daily_cost: Decimal
        -status: String
    }
    class PackageDestination {
        -stay_days: Integer
        -associated_cost: Decimal
    }
    AuthService --> DataValidator : validates input
    AuthService ..> User : authenticates
    User <|-- Client
    User <|-- Admin
    Client "1" --> "0..*" Booking : makes
    Admin "1" --> "0..*" TourPackage : manages
    Admin "1" --> "0..*" Destination : maintains
    TourPackage "1" --> "0..*" Booking : receives
    TourPackage "1" *-- "1..*" PackageDestination : contains
    Destination "1" --> "0..*" PackageDestination : is included in
```

(Attributes and methods are shortened here. The full list is in `diagrams_en/02_classes_en.drawio`.)

## 4. Diagram 3 - BPMN (3 processes, in plain steps)

**Process 1 - Manage destinations (FR-03..FR-06)**
1. Admin enters credentials.
2. System checks the bcrypt hash and the ADMIN role. If wrong -> **Access Denied**.
3. Admin picks create / list / edit / deactivate / reactivate.
4. System validates fields. If invalid -> error, go back to step 3.
5. System runs the selected action on `destinations` (including reversible deactivation/reactivation) and shows the result.

**Process 2 - Manage tour packages (FR-07..FR-09)**
1. Admin enters credentials. System checks hash + ADMIN role (else **Access Denied**).
2. Admin chooses destinations, dates and slots.
3. System validates: `end > start` and `slots > 0`. If invalid -> error, go back to step 2.
4. System calculates the total cost from the destinations (FR-08).
5. System saves the package and its details. Result: **Package Published**.

**Process 3 - Sign up, log in and book (FR-01, 02, 09, 10, 11)**
1. Client: "Has an account?" **No** -> enters name, email, password. System validates format and unique email, hashes the password (bcrypt), saves the client.
2. Client logs in. System checks credentials. Wrong -> "attempts < 3?" **Yes** -> try again. **No** (3 failures) -> **Account Locked**.
3. System shows the available packages. Client chooses **Book** or **History**.
4. Book: Client picks a package and number of people -> System validates slots and quantity -> calculates the price -> saves the booking and takes the slots. Result: **Booking Confirmed**.
5. History: System reads the client's bookings. Result: **History Viewed**.

## 5. Diagram 4 - Database

See `03_database.md`. Five tables: `users`, `destinations`, `tour_packages`, `package_destinations` (N:M link), `bookings`.

## 6. Traceability: one rule, all the way down

| UC | FR / NFR | BPMN | Class diagram | Code (service method) | Tables |
|---|---|---|---|---|---|
| UC-01 | FR-01, NFR-01 | P3 | AuthService, Client | `AuthService.register_user` | users |
| UC-02 | FR-02 | P1, P2, P3 | AuthService, User | `AuthService.login` | users |
| UC-03 | FR-03 | P1 | Admin, Destination | `DestinationService.register` | destinations |
| UC-04 | FR-04 | P1 | Admin, Destination | `DestinationService.modify` | destinations |
| UC-05 | FR-05 | P1 | Admin, Destination | `DestinationService.deactivate` / `reactivate` | destinations, package_destinations |
| UC-06 | FR-06 | P1 | Destination | `DestinationService.list_available` | destinations |
| UC-07 | FR-07 | P2 | Admin, TourPackage, PackageDestination | `PackageService.create_package` | tour_packages, package_destinations |
| UC-08 | FR-08 | P2, P3 | TourPackage, Booking | `TourPackage.calculate_cost`, `Booking.calculate_total` | - |
| UC-09 | FR-09 | P3 | TourPackage | `PackageService.list_bookable` / `check_availability` | tour_packages |
| UC-10 | FR-10 | P3 | Client, Booking, TourPackage | `BookingService.make_booking` | bookings, tour_packages |
| UC-11 | FR-11 | P3 | Client, Booking | `BookingService.get_booking_history` | bookings |
| UC-12 | NFR-01, NFR-02 | all | DataValidator | `validators.py`, `security.py` | - |
