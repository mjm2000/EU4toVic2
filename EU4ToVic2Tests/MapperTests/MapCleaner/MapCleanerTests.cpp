#include "MapCleaner/MapCleaner.h"
#include "gtest/gtest.h"

using V2::MapCleaner;

namespace
{
// Provinces are the cells of a grid, numbered from 1, row by row. Every shared side is 10 pixels long. '.' belongs to nobody.
struct Grid
{
	std::map<int, MapCleaner::Land> lands;
	std::map<int, std::map<int, int>> borders;

	explicit Grid(const std::vector<std::string>& rows)
	{
		const auto width = static_cast<int>(rows.front().size());
		for (auto y = 0; y < static_cast<int>(rows.size()); ++y)
			for (auto x = 0; x < width; ++x)
			{
				const auto id = y * width + x + 1;
				if (rows[y][x] != '.')
					lands[id] = {std::string(3, rows[y][x]), "europe", false};
				if (x + 1 < width)
					borders[id][id + 1] = borders[id + 1][id] = 10;
				if (y + 1 < static_cast<int>(rows.size()))
					borders[id][id + width] = borders[id + width][id] = 10;
			}
	}
	[[nodiscard]] std::map<int, std::string> clean(const MapCleaner::STRENGTH strength,
		 const std::map<std::string, int>& capitals = {},
		 const std::vector<std::set<int>>& states = {}) const
	{
		return MapCleaner(lands, borders, states, capitals).clean(strength);
	}
};
constexpr auto light = MapCleaner::STRENGTH::Light;
constexpr auto strong = MapCleaner::STRENGTH::Strong;
using Changes = std::map<int, std::string>;
} // namespace

TEST(V2World_MapCleanerTests, pocketsGoToTheCountryAroundThem)
{
	const Grid grid({"AAAA.BB", "ABAA.BB", "AAAA.BB"});
	EXPECT_EQ((Changes{{9, "AAA"}}), grid.clean(light));
}

TEST(V2World_MapCleanerTests, countriesInsideOthersSurvive)
{
	const Grid grid({"AAAA", "ABAA", "AAAA"});
	EXPECT_TRUE(grid.clean(light, {{"BBB", 6}}).empty());
	EXPECT_TRUE(grid.clean(strong, {{"BBB", 6}}).empty());
}

TEST(V2World_MapCleanerTests, thePartWithTheCapitalIsTheCountry)
{
	const Grid grid({"AAAAA.BB", "ABAAA.BB", "AAAAA.BB"});
	EXPECT_TRUE(grid.clean(light, {{"BBB", 10}}).empty()); // the other part is too large to be a pocket
	const Grid small({"AAAA.B", "ABAA.B", "AAAA.B"});
	EXPECT_TRUE(!small.clean(light, {{"BBB", 8}}).contains(8));
}

TEST(V2World_MapCleanerTests, largePocketsNeedAStrongHand)
{
	const Grid grid({"AAAAAA.BBB", "ABBBBA.BBB", "AAAAAA.BBB"});
	EXPECT_TRUE(grid.clean(light).empty());
	EXPECT_EQ(4, grid.clean(strong).size());
}

TEST(V2World_MapCleanerTests, coastalPocketsNeedAStrongHand)
{
	Grid grid({"AAAA.BB", "ABAA.BB", "AAAA.BB"});
	grid.lands.at(9).coastal = true;
	EXPECT_TRUE(grid.clean(light).empty());
	EXPECT_EQ((Changes{{9, "AAA"}}), grid.clean(strong));
}

TEST(V2World_MapCleanerTests, overseasPortsAreLeftAlone)
{
	Grid grid({"AAAA.BB", "ABAA.BB", "AAAA.BB"});
	grid.lands.at(9).coastal = true;
	grid.lands.at(9).continent = "asia";
	EXPECT_TRUE(grid.clean(strong, {{"BBB", 6}}, {{1, 2, 3, 8, 9, 10}}).empty());
}

TEST(V2World_MapCleanerTests, footholdsAcrossTheSeaAreLeftAlone)
{
	// B's capital is on an island of its own, like London, and a strait leads to the coast of A.
	Grid grid({"BB.BAAA", "BB.AAAA"});
	grid.borders[2][4] = grid.borders[4][2] = 1;
	grid.lands.at(4).coastal = true;
	const std::vector<std::set<int>> states{{4, 5, 6, 11, 12}};
	EXPECT_TRUE(grid.clean(strong, {{"BBB", 1}, {"AAA", 7}}, states).empty());

	grid.borders[2][4] = grid.borders[4][2] = 0;
	grid.borders[2].erase(4);
	grid.borders[4].erase(2);
	EXPECT_TRUE(grid.clean(strong, {{"BBB", 1}, {"AAA", 7}}, states).empty());

	grid.lands.at(4).coastal = false; // inland there is no excuse
	EXPECT_EQ((Changes{{4, "AAA"}}), grid.clean(strong, {{"BBB", 1}, {"AAA", 7}}, states));
}

TEST(V2World_MapCleanerTests, singleProvincesDoNotSplitStates)
{
	const Grid grid({"AAABBB", "AABBBB"});
	const std::vector<std::set<int>> states{{3, 4, 5, 6}};
	EXPECT_EQ((Changes{{3, "BBB"}}), grid.clean(light, {}, states));
	EXPECT_TRUE(grid.clean(light, {{"AAA", 3}}, states).empty());
}

TEST(V2World_MapCleanerTests, smallCountriesKeepTheirShareOfAState)
{
	const Grid grid({"AAABBB"});
	EXPECT_TRUE(grid.clean(light, {}, {{3, 4, 5, 6}}).empty());
	const Grid tiny({"AABBBB"});
	EXPECT_TRUE(tiny.clean(strong, {{"AAA", 1}}, {{2, 3, 4, 5}}).empty());
}

TEST(V2World_MapCleanerTests, countriesAreNotTornApart)
{
	const Grid grid({"BBBBB", "AAAAA", "BBBBB"});
	EXPECT_FALSE(grid.clean(strong, {{"AAA", 6}, {"BBB", 1}}, {{2, 3, 4, 8, 13, 12, 14}}).contains(8));
}

TEST(V2World_MapCleanerTests, spikesAreCutByAStrongHandOnly)
{
	const Grid grid({"AABBBB", "AAAABB", "AABBBB"});
	EXPECT_TRUE(grid.clean(light).empty());
	EXPECT_TRUE(grid.clean(strong).contains(10));
}

TEST(V2World_MapCleanerTests, cleanMapsStayAsTheyAre)
{
	const Grid grid({"AAABBB", "AAABBB", "CCCDDD", "CCCDDD"});
	EXPECT_TRUE(grid.clean(strong, {}, {{1, 2, 3, 7, 8, 9}, {4, 5, 6, 10, 11, 12}}).empty());
}
