"""BFO 2020 core class hierarchy (36 classes), used as the built-in top-level ontology.

Source: Basic Formal Ontology 2020 (ISO/IEC 21838-2), BFO-ontology/BFO-2020,
release-2024-01-29, ``src/owl/bfo-core.owl``:
https://raw.githubusercontent.com/BFO-ontology/BFO-2020/release-2024-01-29/src/owl/bfo-core.owl

Labels, definitions (IAO_0000115 / elucidation) and examples (IAO_0000112) are
reproduced from bfo-core.owl, licensed under CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/).  The Python representation and
layout are original to OntologyFlow.
"""

from __future__ import annotations

from dataclasses import dataclass

ONTOLOGY_NAME = "BFO 2020"
NAMESPACE = "Bfo2020"
IRI_PREFIX = "http://purl.obolibrary.org/obo/BFO_"
SOURCE_URL = "https://raw.githubusercontent.com/BFO-ontology/BFO-2020/release-2024-01-29/src/owl/bfo-core.owl"
LICENSE = "CC BY 4.0"


@dataclass(frozen=True)
class BfoRow:
    """One BFO 2020 class from bfo-core.owl."""

    number: str
    parent_number: str | None
    label: str
    curation: str
    definition: str
    examples: str

    @property
    def bfo_id(self) -> str:
        return f"BFO:{self.number}"

    @property
    def iri(self) -> str:
        return IRI_PREFIX + self.number

    @property
    def parent_id(self) -> str | None:
        return f"BFO:{self.parent_number}" if self.parent_number else None


BFO_ROWS: tuple[BfoRow, ...] = (
    BfoRow(
        number='0000001',
        parent_number=None,
        label='entity',
        curation='001-BFO',
        definition='(Elucidation) An entity is anything that exists or has existed or will exist',
        examples="Julius Caesar; the Second World War; your body mass index; Verdi's Requiem",
    ),
    BfoRow(
        number='0000002',
        parent_number='0000001',
        label='continuant',
        curation='008-BFO',
        definition='(Elucidation) A continuant is an entity that persists, endures, or continues to exist through time while maintaining its identity',
        examples="A human being; a tennis ball; a cave; a region of space; someone's temperature",
    ),
    BfoRow(
        number='0000003',
        parent_number='0000001',
        label='occurrent',
        curation='077-BFO',
        definition='(Elucidation) An occurrent is an entity that unfolds itself in time or it is the start or end of such an entity or it is a temporal or spatiotemporal region',
        examples='As for process, history, process boundary, spatiotemporal region, zero-dimensional temporal region, one-dimensional temporal region, temporal interval, temporal instant.',
    ),
    BfoRow(
        number='0000004',
        parent_number='0000002',
        label='independent continuant',
        curation='017-BFO',
        definition='b is an independent continuant =Def b is a continuant & there is no c such that b specifically depends on c or b generically depends on c',
        examples='An atom; a molecule; an organism; a heart; a chair; the bottom right portion of a human torso; a leg; the interior of your mouth; a spatial region; an orchestra',
    ),
    BfoRow(
        number='0000006',
        parent_number='0000141',
        label='spatial region',
        curation='035-BFO',
        definition='(Elucidation) A spatial region is a continuant entity that is a continuant part of the spatial projection of a portion of spacetime at a given time',
        examples='As for zero-dimensional spatial region, one-dimensional spatial region, two-dimensional spatial region, three-dimensional spatial region',
    ),
    BfoRow(
        number='0000008',
        parent_number='0000003',
        label='temporal region',
        curation='100-BFO',
        definition='(Elucidation) A temporal region is an occurrent over which processes can unfold',
        examples='As for zero-dimensional temporal region and one-dimensional temporal region',
    ),
    BfoRow(
        number='0000009',
        parent_number='0000006',
        label='two-dimensional spatial region',
        curation='039-BFO',
        definition='(Elucidation) A two-dimensional spatial region is a spatial region that is a whole consisting of a surface together with zero or more surfaces which may have spatial regions of lower dimension as parts',
        examples='The surface of a sphere-shaped part of space; an infinitely thin plane in space',
    ),
    BfoRow(
        number='0000011',
        parent_number='0000003',
        label='spatiotemporal region',
        curation='095-BFO',
        definition='(Elucidation) A spatiotemporal region is an occurrent that is an occurrent part of spacetime',
        examples='The spatiotemporal region occupied by the development of a cancer tumour; the spatiotemporal region occupied by an orbiting satellite',
    ),
    BfoRow(
        number='0000015',
        parent_number='0000003',
        label='process',
        curation='083-BFO',
        definition='(Elucidation) p is a process means p is an occurrent that has some temporal proper part and for some time t, p has some material entity as participant',
        examples='An act of selling; the life of an organism; a process of sleeping; a process of cell-division; a beating of the heart; a process of meiosis; the taxiing of an aircraft; the programming of a computer',
    ),
    BfoRow(
        number='0000016',
        parent_number='0000017',
        label='disposition',
        curation='062-BFO',
        definition="(Elucidation) A disposition b is a realizable entity such that if b ceases to exist then its bearer is physically changed & b's realization occurs when and because this bearer is in some special physical circumstances & this realization occurs in virtue of the bearer's physical make-up",
        examples='An atom of element X has the disposition to decay to an atom of element Y; the cell wall is disposed to transport cellular material through endocytosis and exocytosis; certain people have a predisposition to colon cancer; children are innately disposed to categorize objects in certain ways',
    ),
    BfoRow(
        number='0000017',
        parent_number='0000020',
        label='realizable entity',
        curation='058-BFO',
        definition='(Elucidation) A realizable entity is a specifically dependent continuant that inheres in some independent continuant which is not a spatial region & which is of a type some instances of which are realized in processes of a correlated type',
        examples='The role of being a doctor; the role of this boundary to delineate where Utah and Colorado meet; the function of your reproductive organs; the disposition of your blood to coagulate; the disposition of this piece of metal to conduct electricity',
    ),
    BfoRow(
        number='0000018',
        parent_number='0000006',
        label='zero-dimensional spatial region',
        curation='037-BFO',
        definition='(Elucidation) A zero-dimensional spatial region is one or a collection of more than one spatially disjoint points in space',
        examples='The spatial region occupied at some time instant by the North Pole',
    ),
    BfoRow(
        number='0000019',
        parent_number='0000020',
        label='quality',
        curation='055-BFO',
        definition='(Elucidation) A quality is a specifically dependent continuant that, in contrast to roles and dispositions, does not require any further process in order to be realized',
        examples='The colour of a tomato; the ambient temperature of this portion of air; the length of the circumference of your waist; the shape of your nose; the shape of your nostril; the mass of this piece of gold',
    ),
    BfoRow(
        number='0000020',
        parent_number='0000002',
        label='specifically dependent continuant',
        curation='050-BFO',
        definition='b is a specifically dependent continuant =Def b is a continuant & there is some independent continuant c which is not a spatial region & which is such that b specifically depends on c',
        examples="(with multiple bearers) John's love for Mary; the ownership relation between John and this statue; the relation of authority between John and his subordinates",
    ),
    BfoRow(
        number='0000023',
        parent_number='0000017',
        label='role',
        curation='061-BFO',
        definition='(Elucidation) A role b is a realizable entity such that b exists because there is some single bearer that is in some special physical, social, or institutional set of circumstances in which this bearer does not have to be & b is not such that, if it ceases to exist, then the physical make-up of the bearer is thereby changed',
        examples='The priest role; the student role; the role of subject in a clinical trial; the role of a stone in marking a property boundary; the role of a boundary to demarcate two neighbouring administrative territories; the role of a building in serving as a military target',
    ),
    BfoRow(
        number='0000024',
        parent_number='0000040',
        label='fiat object part',
        curation='027-BFO',
        definition='(Elucidation) A fiat object part b is a material entity & such that if b exists then it is continuant part of some object c & demarcated from the remainder of c by one or more fiat surfaces',
        examples='The upper and lower lobes of the left lung; the dorsal and ventral surfaces of the body; the Western hemisphere of the Earth; the FMA:regional parts of an intact human body',
    ),
    BfoRow(
        number='0000026',
        parent_number='0000006',
        label='one-dimensional spatial region',
        curation='038-BFO',
        definition='(Elucidation) A one-dimensional spatial region is a whole consisting of a line together with zero or more lines which may have points as parts',
        examples='An edge of a cube-shaped portion of space; a line connecting two points; two parallel lines extended in space',
    ),
    BfoRow(
        number='0000027',
        parent_number='0000040',
        label='object aggregate',
        curation='025-BFO',
        definition='(Elucidation) An object aggregate is a material entity consisting exactly of a plurality of objects as member parts which together form a unit',
        examples='The aggregate of the musicians in a symphony orchestra and their instruments; the aggregate of bearings in a constant velocity axle joint; the nitrogen atoms in the atmosphere; a collection of cells in a blood biobank',
    ),
    BfoRow(
        number='0000028',
        parent_number='0000006',
        label='three-dimensional spatial region',
        curation='040-BFO',
        definition='(Elucidation) A three-dimensional spatial region is a whole consisting of a spatial volume together with zero or more spatial volumes which may have spatial regions of lower dimension as parts',
        examples='A cube-shaped region of space; a sphere-shaped region of space; the region of space occupied by all and only the planets in the solar system at some point in time',
    ),
    BfoRow(
        number='0000029',
        parent_number='0000141',
        label='site',
        curation='034-BFO',
        definition='(Elucidation) A site is a three-dimensional immaterial entity whose boundaries either (partially or wholly) coincide with the boundaries of one or more material entities or have locations determined in relation to some material entity',
        examples='A hole in a portion of cheese; a rabbit hole; the Grand Canyon; the Piazza San Marco; the kangaroo-joey-containing hole of a kangaroo pouch; your left nostril (a fiat part - the opening - of your left nasal cavity); the lumen of your gut; the hold of a ship; the interior of the trunk of your car; hole in an engineered floor joist',
    ),
    BfoRow(
        number='0000030',
        parent_number='0000040',
        label='object',
        curation='024-BFO',
        definition='(Elucidation) An object is a material entity which manifests causal unity & is of a type instances of which are maximal relative to the sort of causal unity manifested',
        examples='An organism; a fish tank; a planet; a laptop; a valve; a block of marble; an ice cube',
    ),
    BfoRow(
        number='0000031',
        parent_number='0000002',
        label='generically dependent continuant',
        curation='074-BFO',
        definition='(Elucidation) A generically dependent continuant is an entity that exists in virtue of the fact that there is at least one of what may be multiple copies which is the content or the pattern that multiple copies would share',
        examples='The pdf file on your laptop; the pdf file that is a copy thereof on my laptop; the sequence of this protein molecule; the sequence that is a copy thereof in that protein molecule; the content that is shared by a string of dots and dashes written on a page and the transmitted Morse code signal; the content of a sentence; an engineering blueprint',
    ),
    BfoRow(
        number='0000034',
        parent_number='0000016',
        label='function',
        curation='064-BFO',
        definition="(Elucidation) A function is a disposition that exists in virtue of its bearer's physical make-up & this physical make-up is something the bearer possesses because it came into being either through evolution (in the case of natural biological entities) or through intentional design (in the case of artefacts) in order to realize processes of a certain sort",
        examples='The function of a hammer to drive in nails; the function of a heart pacemaker to regulate the beating of a heart through electricity',
    ),
    BfoRow(
        number='0000035',
        parent_number='0000003',
        label='process boundary',
        curation='084-BFO',
        definition='p is a process boundary =Def p is a temporal part of a process & p has no proper temporal parts',
        examples='The boundary between the 2nd and 3rd year of your life',
    ),
    BfoRow(
        number='0000038',
        parent_number='0000008',
        label='one-dimensional temporal region',
        curation='103-BFO',
        definition='(Elucidation) A one-dimensional temporal region is a temporal region that is a whole that has a temporal interval and zero or more temporal intervals and temporal instants as parts',
        examples='The temporal region during which a process occurs',
    ),
    BfoRow(
        number='0000040',
        parent_number='0000004',
        label='material entity',
        curation='019-BFO',
        definition='(Elucidation) A material entity is an independent continuant has some portion of matter as continuant part',
        examples='A human being; the undetached arm of a human being; an aggregate of human beings',
    ),
    BfoRow(
        number='0000140',
        parent_number='0000141',
        label='continuant fiat boundary',
        curation='029-BFO',
        definition='(Elucidation) A continuant fiat boundary b is an immaterial entity that is of zero, one or two dimensions & such that there is no time t when b has a spatial region as continuant part & whose location is determined in relation to some material entity',
        examples='As for fiat point, fiat line, fiat surface',
    ),
    BfoRow(
        number='0000141',
        parent_number='0000004',
        label='immaterial entity',
        curation='028-BFO',
        definition='b is an immaterial entity =Def b is an independent continuant which is such that there is no time t when it has a material entity as continuant part',
        examples='As for fiat point, fiat line, fiat surface, site',
    ),
    BfoRow(
        number='0000142',
        parent_number='0000140',
        label='fiat line',
        curation='032-BFO',
        definition='(Elucidation) A fiat line is a one-dimensional continuant fiat boundary that is continuous',
        examples='The Equator; all geopolitical boundaries; all lines of latitude and longitude; the median sulcus of your tongue; the line separating the outer surface of the mucosa of the lower lip from the outer surface of the skin of the chin',
    ),
    BfoRow(
        number='0000145',
        parent_number='0000019',
        label='relational quality',
        curation='057-BFO',
        definition='b is a relational quality =Def b is a quality & there exists c and d such that c and d are not identical & b specifically depends on c & b specifically depends on d',
        examples='A marriage bond; an instance of love; an obligation between one person and another',
    ),
    BfoRow(
        number='0000146',
        parent_number='0000140',
        label='fiat surface',
        curation='033-BFO',
        definition='(Elucidation) A fiat surface is a two-dimensional continuant fiat boundary that is self-connected',
        examples='The surface of the Earth; the plane separating the smoking from the non-smoking zone in a restaurant',
    ),
    BfoRow(
        number='0000147',
        parent_number='0000140',
        label='fiat point',
        curation='031-BFO',
        definition='(Elucidation) A fiat point is a zero-dimensional continuant fiat boundary that consists of a single point',
        examples='The geographic North Pole; the quadripoint where the boundaries of Colorado, Utah, New Mexico and Arizona meet; the point of origin of some spatial coordinate system',
    ),
    BfoRow(
        number='0000148',
        parent_number='0000008',
        label='zero-dimensional temporal region',
        curation='102-BFO',
        definition='(Elucidation) A zero-dimensional temporal region is a temporal region that is a whole consisting of one or more separated temporal instants as parts',
        examples='A temporal region that is occupied by a process boundary; the moment at which a finger is detached in an industrial accident',
    ),
    BfoRow(
        number='0000182',
        parent_number='0000015',
        label='history',
        curation='138-BFO',
        definition='(Elucidation) A history is a process that is the sum of the totality of processes taking place in the spatiotemporal region occupied by the material part of a material entity',
        examples='The life of an organism from the beginning to the end of its existence',
    ),
    BfoRow(
        number='0000202',
        parent_number='0000038',
        label='temporal interval',
        curation='155-BFO',
        definition='(Elucidation) A temporal interval is a one-dimensional temporal region that is continuous, thus without gaps or breaks',
        examples='The year 2018.',
    ),
    BfoRow(
        number='0000203',
        parent_number='0000148',
        label='temporal instant',
        curation='209-BFO',
        definition='(Elucidation) A temporal instant is a zero-dimensional temporal region that has no proper temporal part',
        examples='The millennium',
    ),
)

BFO_CLASS_COUNT = len(BFO_ROWS)
BFO_ROOT_ID = "BFO:0000001"


def row_by_id(bfo_id: str) -> BfoRow | None:
    return next((row for row in BFO_ROWS if row.bfo_id == bfo_id), None)
