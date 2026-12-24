import pytest

from quantum_traffic.matching import local_heading, name_similarity, normalize, parse_point_name


@pytest.mark.parametrize(
    "raw, esperado",
    [
        ("Calle del Doctor Esquerdo", "esquerdo"),
        ("Paseo de la Castellana", "castellana"),
        ("Calle de O'Donnell", "odonnell"),
        ("Calle de María de Molina", "maria molina"),
        ("Carrera de San Jerónimo", "jeronimo"),
        ("CRA. SAN JERONIMO", "jeronimo"),
    ],
)
def test_normalize(raw, esperado):
    assert normalize(raw) == esperado


@pytest.mark.parametrize(
    "nombre, calle, heading",
    [
        ("Pº Castellana N-S - Ayala-Pl. Colon", "castellana", (0.0, -1.0)),
        ("Dr.Esquerdo 43 S-N - Jorge Juan - Fundadores", "esquerdo", (0.0, 1.0)),
        ("O´Donnell E-O - Aguirre-Alcala", "odonnell", (-1.0, 0.0)),
        ("Sagasta, 2 O-E - Gta. Bilbao-Mejia Lequerica", "sagasta", (1.0, 0.0)),
        (
            "(AFOROS) Bravo Murillo, 75 N-S(Cristóbal Bordiu-Rios Rosas)",
            "bravo murillo",
            (0.0, -1.0),
        ),
        ("CEDACEROS S-N(CARRERA SAN JERONIMO-ALCALA)", "cedaceros", (0.0, 1.0)),
    ],
)
def test_parse_point_name(nombre, calle, heading):
    p = parse_point_name(nombre)
    assert p.street == calle
    assert p.heading == pytest.approx(heading)
    assert not p.partial and not p.tunnel


def test_parse_especiales():
    tunel = parse_point_name("Maria Molina (Debajo Tunel) O-E - Serrano-Velazquez")
    assert tunel.tunnel and not tunel.partial
    assert parse_point_name("(MICRO) DR. ESQUERDO N-S(DELANTE GRUPO 1 SALIDA)").partial
    assert parse_point_name("(TACTICO) GIRO IZQUIERDA EUGENIO SALAZAR").partial
    assert parse_point_name("ALCALA O-E (SALIDA PARKING)").partial


def test_name_similarity():
    assert name_similarity("castellana", normalize("Paseo de la Castellana")) == 1.0
    assert name_similarity("odonnell", normalize("Calle de Alcalá")) < 0.5


def test_local_heading():
    shape = [(0, 0), (10, 0), (10, 10)]
    assert local_heading(shape, 5, 1) == pytest.approx((1, 0))
    assert local_heading(shape, 11, 6) == pytest.approx((0, 1))
