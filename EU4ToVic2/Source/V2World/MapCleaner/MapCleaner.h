#ifndef MAP_CLEANER_H
#define MAP_CLEANER_H
#include <map>
#include <set>
#include <string>
#include <vector>

namespace V2
{
// Straightens the borders EU4 left behind: pockets inside other countries, states shared for the sake of a single province, spikes.
// No country disappears, capitals stay where they are and overseas ports are left alone,
// be it Goa or an English Calais.
class MapCleaner
{
  public:
	enum class STRENGTH
	{
		Light,
		Strong
	};
	struct Land
	{
		std::string owner; // never empty
		std::string continent;
		bool coastal = false;
	};
	struct Counts
	{
		int pockets = 0;
		int states = 0;
		int spikes = 0;
	};

	MapCleaner(std::map<int, Land> theLands,
		 const std::map<int, std::map<int, int>>& theBorders,
		 std::vector<std::set<int>> theStates,
		 std::map<std::string, int> theCapitals);

	// Returns the provinces that change hands, and their new owners.
	std::map<int, std::string> clean(STRENGTH strength);

	[[nodiscard]] const auto& getCounts() const { return counts; }

  private:
	[[nodiscard]] std::vector<std::set<int>> getParts(const std::string& owner) const;
	[[nodiscard]] std::map<std::string, int> getForeignBorders(const std::set<int>& provinces) const;
	[[nodiscard]] bool isCapital(int province) const;
	[[nodiscard]] bool isOverseasPort(int province) const;
	void findLandmasses();
	[[nodiscard]] bool wouldSplitOwner(int province) const;
	[[nodiscard]] bool mayLeave(int province) const;
	void give(int province, const std::string& newOwner);

	bool dissolvePockets(STRENGTH strength);
	bool uniteStates(STRENGTH strength);
	bool cutSpikes();

	std::map<int, Land> lands;
	std::map<int, std::map<int, int>> borders; // between owned provinces only
	std::map<int, int> landmasses;				  // province -> number of its island or continent
	std::vector<std::set<int>> states;
	std::map<std::string, int> capitals;
	std::map<std::string, std::set<int>> holdings; // owner -> provinces
	std::map<int, std::string> changes;
	Counts counts;
};
} // namespace V2

#endif // MAP_CLEANER_H
