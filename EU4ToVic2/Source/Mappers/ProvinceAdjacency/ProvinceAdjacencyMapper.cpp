#include "ProvinceAdjacencyMapper.h"
#include "Log.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

namespace
{
std::vector<std::string> splitLine(const std::string& line)
{
	std::vector<std::string> fields;
	std::stringstream stream(line);
	std::string field;
	while (std::getline(stream, field, ';'))
		fields.push_back(field);
	return fields;
}

// The game takes numbers with trailing junk, and there's a "223." in the Greater Flavor Mod.
bool isNumber(const std::string& text)
{
	const auto digits = std::min(text.find_first_not_of("0123456789"), text.size());
	return digits > 0 && digits < 7;
}

int32_t readInt(const std::array<unsigned char, 54>& header, const size_t at)
{
	return static_cast<int32_t>(static_cast<uint32_t>(header[at]) | static_cast<uint32_t>(header[at + 1]) << 8 |
										 static_cast<uint32_t>(header[at + 2]) << 16 | static_cast<uint32_t>(header[at + 3]) << 24);
}
} // namespace

mappers::ProvinceAdjacencyMapper::ProvinceAdjacencyMapper(const std::filesystem::path& mapFolder)
{
	std::ifstream definitions(mapFolder / "definition.csv");
	std::ifstream bitmap(mapFolder / "provinces.bmp", std::ios::binary);
	std::ifstream adjacencies(mapFolder / "adjacencies.csv");
	load(definitions, bitmap, adjacencies);
}

mappers::ProvinceAdjacencyMapper::ProvinceAdjacencyMapper(std::istream& definitions, std::istream& bitmap, std::istream& adjacencies)
{
	load(definitions, bitmap, adjacencies);
}

void mappers::ProvinceAdjacencyMapper::load(std::istream& definitions, std::istream& bitmap, std::istream& adjacencies)
{
	importDefinitions(definitions);
	importBitmap(bitmap);
	importAdjacencies(adjacencies);
}

void mappers::ProvinceAdjacencyMapper::importDefinitions(std::istream& definitions)
{
	std::string line;
	while (std::getline(definitions, line))
	{
		const auto fields = splitLine(line);
		if (fields.size() < 4 || !isNumber(fields[0]) || !isNumber(fields[1]) || !isNumber(fields[2]) || !isNumber(fields[3]))
			continue;
		const auto color = std::stoul(fields[1]) << 16 | std::stoul(fields[2]) << 8 | std::stoul(fields[3]);
		colors.emplace(static_cast<unsigned int>(color), std::stoi(fields[0]));
	}
}

void mappers::ProvinceAdjacencyMapper::importBitmap(std::istream& bitmap)
{
	std::array<unsigned char, 54> header{};
	bitmap.read(reinterpret_cast<char*>(header.data()), header.size());
	const auto width = readInt(header, 18);
	const auto height = std::abs(readInt(header, 22));
	const auto bitsPerPixel = header[28] | header[29] << 8;
	if (!bitmap || header[0] != 'B' || header[1] != 'M' || bitsPerPixel != 24 || readInt(header, 30) != 0 || width <= 0 || height <= 0)
	{
		Log(LogLevel::Warning) << "The Vic2 province map is missing or not a 24 bit bitmap.";
		return;
	}
	bitmap.seekg(readInt(header, 10));

	std::vector<unsigned char> bytes((static_cast<size_t>(width) * 3 + 3) / 4 * 4);
	std::vector<int> previous;
	std::vector<int> current(width);
	const auto touch = [this](const int one, const int other) {
		if (one == other || one == 0 || other == 0)
			return;
		++borders[one][other];
		++borders[other][one];
	};

	for (auto y = 0; y < height; ++y)
	{
		if (!bitmap.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(bytes.size())))
		{
			Log(LogLevel::Warning) << "The Vic2 province map is cut short.";
			borders.clear();
			return;
		}
		auto lastColor = 0xFFFFFFFFU;
		auto lastProvince = 0;
		for (auto x = 0; x < width; ++x)
		{
			const auto color = static_cast<unsigned int>(bytes[x * 3 + 2] << 16 | bytes[x * 3 + 1] << 8 | bytes[x * 3]);
			if (color != lastColor)
			{
				const auto match = colors.find(color);
				lastProvince = match == colors.end() ? 0 : match->second;
				lastColor = color;
			}
			current[x] = lastProvince;
			if (x > 0)
				touch(current[x - 1], current[x]);
			if (!previous.empty())
				touch(previous[x], current[x]);
		}
		if (width > 2)
			touch(current.back(), current.front()); // the world is round
		previous = current;
	}
}

void mappers::ProvinceAdjacencyMapper::importAdjacencies(std::istream& adjacencies)
{
	if (borders.empty())
		return;
	std::string line;
	while (std::getline(adjacencies, line))
	{
		const auto fields = splitLine(line);
		if (fields.size() < 3 || !isNumber(fields[0]) || !isNumber(fields[1]))
			continue;
		const auto from = std::stoi(fields[0]);
		const auto to = std::stoi(fields[1]);
		if (fields[2] == "impassable")
		{
			borders[from].erase(to);
			borders[to].erase(from);
		}
		else if (fields[2] == "sea" || fields[2] == "land")
		{
			// A strait holds a country together, but it's hardly a border.
			borders[from].emplace(to, 1);
			borders[to].emplace(from, 1);
		}
	}
}
