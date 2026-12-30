#ifndef HISTORY_DIGEST_H
#define HISTORY_DIGEST_H
#include <filesystem>
#include <ostream>
#include <string>

namespace EU4
{
class World;
}
namespace mappers
{
class CountryMappings;
class ProvinceMapper;
} // namespace mappers

namespace V2
{
// Writes down what happened in the EU4 game as JSON: rulers, finished wars, provinces changing hands.
// Vic2 ignores the file. ai_events.py reads it.
class HistoryDigest
{
  public:
	HistoryDigest(const EU4::World& sourceWorld, const mappers::CountryMappings& countryMapper, const mappers::ProvinceMapper& provinceMapper):
		 sourceWorld(sourceWorld), countryMapper(countryMapper), provinceMapper(provinceMapper)
	{
	}

	void output(const std::filesystem::path& fileName) const;

	// A quoted JSON string. Save games are in Windows-1252 while names from mods are UTF-8, this takes either.
	[[nodiscard]] static std::string quote(const std::string& text);

  private:
	void outputCountries(std::ostream& output) const;
	void outputWars(std::ostream& output) const;
	void outputTransfers(std::ostream& output) const;
	void outputNames(std::ostream& output) const;

	const EU4::World& sourceWorld;
	const mappers::CountryMappings& countryMapper;
	const mappers::ProvinceMapper& provinceMapper;
};
} // namespace V2

#endif // HISTORY_DIGEST_H
