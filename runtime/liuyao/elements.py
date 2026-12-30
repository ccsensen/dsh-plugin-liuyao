STEMS = "甲乙丙丁戊己庚辛壬癸"

BRANCHES = "子丑寅卯辰巳午未申酉戌亥"

CYCLE = tuple(STEMS[i % 10] + BRANCHES[i % 12] for i in range(60))

def xun(pillar: str) -> tuple[str, str]:
    """Return the 甲 head and the two absent branches of this ten-day/hour cycle."""
    head_index = CYCLE.index(pillar) // 10 * 10
    first = (head_index + 10) % 12
    return CYCLE[head_index], BRANCHES[first:first + 2]
ELEMENTS = "木火土金水"

BRANCH_ELEMENTS = "水土木木土火火土金金土水"
