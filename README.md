# Airport Management System

This project is an Airport Management System created for Software Architecture BCS 305.

System will be used to control flight, airport gates, passengers, bookings etc. It is further essential to allow travellers to sign in/up and get on-board their aircraft as well as ensuring that the basic rules in the airport are adhered to.

## Main Features

- Add and view flights.
- Change flight statuses.
Create gates and attach them to flights.
- Register passengers and manage passenger records.
- Let passengers register or continue with an existing email in the Passenger Portal.
- Let passengers register with a password, sign in, view available flights, make bookings, view booking references and check in.
- Let an airport administrator configure the check-in closing time and view a system overview.
- Make staff bookings for space on available-flying aircraft.
- Deny bookings when full flight.
- Check in passengers and assign seats.
- Be attentive to all passengers when the boarding door is open.
- Show the states of flights.

## Use Case Diagram

The updated two-actor use case diagram is available in `diagrams/airport-use-case.puml`. It shows both passenger self-service actions and airport staff operations.

## Code Structure

The prototype uses a simple layered structure so the screens do not contain the airport's business rules:

- `gui.py` – Tkinter presentation layer. It contains the staff pages, Passenger Portal and Administration workspace.
- `main.py` – Optional console entry point and scripted demonstration.
- `services.py` – Application logic for flights, gates, passengers, bookings, check-in and boarding. It also contains the shared airport settings.
- `models.py` – Domain objects: Flight, Gate, Passenger and Booking.
- `tests.py` – Automated tests for the service layer and complete booking workflows.

Both the GUI and console use the same services, so the rules are not duplicated.

## Design Patterns

The project is designed based on the following three patterns:

**1. Observer Pattern**

Used to notify other parts of the system whenever a flight's status changes. An example of this is if a flight is timed down, the departure board updates.

**2. Strategy Pattern**

Used for boarding validation purposes. Conditionals, such as passenger check-in and the open nature of the boarding are checked one by one.

**3. Singleton Pattern**

For use in the airport environment. It ensures that only a single configuration object is shared across the system and not multiple copies.

## How to Run

Ensure that Python 3.8+ is installed.

From the project folder execute the following commands:

Start the desktop GUI (recommended):

```bash
python gui.py
```

The GUI has separate staff pages, a **Passenger Portal**, and an **Administration** page. Passengers register with a name, email and password, then sign in with their email and password to browse available flights, book a seat, view their bookings and check in. Passwords are stored as salted hashes, not plain text. The administrator can change the check-in closing time used by the shared booking service and view a system overview.

This is still a classroom prototype: passenger profiles, password hashes, flights and bookings are held in memory and reset when the app closes. It does not include a production database, password recovery or deployment-level access control.

Begin the console menu:

```bash
python main.py
```

Run the demonstration:

```bash
python main.py demo
```

Run the tests:

```bash
python tests.py
```

## Notes

The system includes, with samples of wings and gates, to enable to features to be readily tested by the system.

The project will be made a small working prototype exhibiting basic aspects of the airport operations and software architecture.
