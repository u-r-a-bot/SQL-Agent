import sqlite3
import os

DB_FILE = "chinook.db"


def setup_database():
    if os.path.exists(DB_FILE):
        os.remove(DB_FILE)

    print(f"Creating database: {DB_FILE}")
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    # Create Artists table
    cursor.execute("""
    CREATE TABLE artists (
        ArtistId INTEGER PRIMARY KEY,
        Name NVARCHAR(120)
    );
    """)

    # Create Albums table
    cursor.execute("""
    CREATE TABLE albums (
        AlbumId INTEGER PRIMARY KEY,
        Title NVARCHAR(160) NOT NULL,
        ArtistId INTEGER NOT NULL,
        FOREIGN KEY (ArtistId) REFERENCES artists (ArtistId)
    );
    """)

    # Create Tracks table
    cursor.execute("""
    CREATE TABLE tracks (
        TrackId INTEGER PRIMARY KEY,
        Name NVARCHAR(200) NOT NULL,
        AlbumId INTEGER,
        MediaTypeId INTEGER NOT NULL,
        GenreId INTEGER,
        Composer NVARCHAR(220),
        Milliseconds INTEGER NOT NULL,
        Bytes INTEGER,
        UnitPrice NUMERIC(10, 2) NOT NULL,
        FOREIGN KEY (AlbumId) REFERENCES albums (AlbumId)
    );
    """)

    # Insert sample data
    artists_data = [
        (1, 'AC/DC'),
        (2, 'Accept'),
        (3, 'Aerosmith')
    ]
    cursor.executemany("INSERT INTO artists (ArtistId, Name) VALUES (?, ?);", artists_data)

    albums_data = [
        (1, 'For Those About To Rock We Salute You', 1),
        (2, 'Balls to the Wall', 2),
        (3, 'Restless and Wild', 2),
        (4, 'Let There Be Rock', 1),
        (5, 'Big Ones', 3)
    ]
    cursor.executemany("INSERT INTO albums (AlbumId, Title, ArtistId) VALUES (?, ?, ?);", albums_data)

    tracks_data = [
        (1, 'For Those About To Rock (We Salute You)', 1, 1, 1, 'Angus Young, Malcolm Young, Brian Johnson', 343719,
         11170334, 0.99),
        (2, 'Balls to the Wall', 2, 2, 1, None, 342562, 5510424, 0.99),
        (3, 'Fast as a Shark', 3, 2, 1, 'F. Baltes, S. Kaufmann, U. Dirkschneider, W. Hoffmann', 230619, 3990994, 0.99),
        (4, 'Restless and Wild', 3, 2, 1, 'F. Baltes, R.A. Smith-Diesel, S. Kaufmann, U. Dirkschneider, W. Hoffmann',
         252051, 4331779, 0.99),
        (5, 'Go Down', 4, 1, 1, 'Angus Young, Malcolm Young, Bon Scott', 331180, 10847611, 0.99),
        (6, 'Deuces Are Wild', 5, 1, 2, 'Steven Tyler, Jim Vallance', 215456, 7033503, 0.99),
        (7, 'Walk On Water', 5, 1, 2, 'Steven Tyler, Joe Perry, Jack Blades, Tommy Shaw', 295600, 9669018, 0.99)
    ]
    cursor.executemany("INSERT INTO tracks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);", tracks_data)

    conn.commit()
    conn.close()
    print("Database created and populated successfully.")
    print("Tables: artists, albums, tracks")


if __name__ == "__main__":
    setup_database()