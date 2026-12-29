#ifndef PROVINCE_ADJACENCY_MAPPER_H
#define PROVINCE_ADJACENCY_MAPPER_H
#include <filesystem>
#include <istream>
#include <map>

namespace mappers
{
// Which provinces of the Vic2 map touch, and along how many pixels. Read from the game's own map files.
class ProvinceAdjacencyMapper
{
  public:
	using Borders = std::map<int, std::map<int, int>>; // province -> neighbor -> shared pixels

	ProvinceAdjacencyMapper() = default;
	explicit ProvinceAdjacencyMapper(const std::filesystem::path& mapFolder);
	ProvinceAdjacencyMapper(std::istream& definitions, std::istream& bitmap, std::istream& adjacencies);

	[[nodiscard]] const auto& getBorders() const { return borders; }

  private:
	void load(std::istream& definitions, std::istream& bitmap, std::istream& adjacencies);
	void importDefinitions(std::istream& definitions);
	void importBitmap(std::istream& bitmap);
	void importAdjacencies(std::istream& adjacencies);

	std::map<unsigned int, int> colors; // rgb -> province
	Borders borders;
};
} // namespace mappers

#endif // PROVINCE_ADJACENCY_MAPPER_H
