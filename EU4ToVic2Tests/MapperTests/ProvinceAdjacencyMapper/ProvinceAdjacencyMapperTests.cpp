#include "ProvinceAdjacency/ProvinceAdjacencyMapper.h"
#include "gtest/gtest.h"
#include <sstream>
#include <vector>

namespace
{
// A 24 bit bitmap; every province is drawn in the color (0, 0, id).
std::string drawMap(const std::vector<std::vector<int>>& rows)
{
	std::string header(54, '\0');
	const auto put = [&header](const size_t at, const unsigned int value) {
		for (auto i = 0; i < 4; ++i)
			header[at + i] = static_cast<char>(value >> 8 * i & 0xFF);
	};
	header[0] = 'B';
	header[1] = 'M';
	put(10, 54);
	put(14, 40);
	put(18, static_cast<unsigned int>(rows.front().size()));
	put(22, static_cast<unsigned int>(rows.size()));
	header[26] = 1;
	header[28] = 24;
	auto data = header;
	for (const auto& row: rows)
	{
		for (const auto id: row)
		{
			data += static_cast<char>(id);
			data += '\0';
			data += '\0';
		}
		data.append((4 - row.size() * 3 % 4) % 4, '\0');
	}
	return data;
}
} // namespace

TEST(Mappers_ProvinceAdjacencyMapperTests, sharedPixelsAreCounted)
{
	std::stringstream definitions(";red;green;blue;x;x\n1;0;0;1;One;x\n2;0;0;2.;Two;x\n3;0;0;3;Three;x\n");
	std::stringstream bitmap(drawMap({{9, 1, 1, 2, 9}, {9, 1, 1, 2, 9}, {9, 3, 3, 3, 9}}));
	std::stringstream adjacencies;
	const mappers::ProvinceAdjacencyMapper mapper(definitions, bitmap, adjacencies);

	const auto& borders = mapper.getBorders();
	ASSERT_EQ(3, borders.size());
	EXPECT_EQ(2, borders.at(1).at(2));
	EXPECT_EQ(2, borders.at(1).at(3));
	EXPECT_EQ(1, borders.at(2).at(3));
	EXPECT_EQ(borders.at(3).at(1), borders.at(1).at(3));
}

TEST(Mappers_ProvinceAdjacencyMapperTests, theWorldIsRound)
{
	std::stringstream definitions("1;0;0;1;One;x\n2;0;0;2;Two;x\n");
	std::stringstream bitmap(drawMap({{1, 9, 9, 2}}));
	std::stringstream adjacencies;
	const mappers::ProvinceAdjacencyMapper mapper(definitions, bitmap, adjacencies);

	EXPECT_EQ(1, mapper.getBorders().at(1).at(2));
}

TEST(Mappers_ProvinceAdjacencyMapperTests, straitsConnectAndImpassableBordersDoNot)
{
	std::stringstream definitions("1;0;0;1;One;x\n2;0;0;2;Two;x\n3;0;0;3;Three;x\n");
	std::stringstream bitmap(drawMap({{9, 1, 2, 9, 3, 9}}));
	std::stringstream adjacencies("From;To;Type;Through;Data;Comment\n1;2;impassable;0;0;Mountains\n2;3;sea;9;0;Strait\n1;3;canal;9;1;Canal\n");
	const mappers::ProvinceAdjacencyMapper mapper(definitions, bitmap, adjacencies);

	const auto& borders = mapper.getBorders();
	EXPECT_FALSE(borders.at(1).contains(2));
	EXPECT_TRUE(borders.at(2).contains(3));
	EXPECT_TRUE(borders.at(3).contains(2));
	EXPECT_FALSE(borders.at(1).contains(3));
}

TEST(Mappers_ProvinceAdjacencyMapperTests, brokenMapsGiveNoBorders)
{
	std::stringstream definitions("1;0;0;1;One;x\n2;0;0;2;Two;x\n");
	std::stringstream notABitmap("nonsense");
	auto cut = drawMap({{1, 2}, {1, 2}});
	cut.resize(cut.size() - 4);
	std::stringstream cutBitmap(cut);
	std::stringstream adjacencies("1;2;sea;9;0;Strait\n");
	std::stringstream sameDefinitions("1;0;0;1;One;x\n2;0;0;2;Two;x\n");
	std::stringstream sameAdjacencies("1;2;sea;9;0;Strait\n");

	EXPECT_TRUE(mappers::ProvinceAdjacencyMapper(definitions, notABitmap, adjacencies).getBorders().empty());
	EXPECT_TRUE(mappers::ProvinceAdjacencyMapper(sameDefinitions, cutBitmap, sameAdjacencies).getBorders().empty());
}
