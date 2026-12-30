#ifndef EU4_COUNTRY_HISTORY_DATE_H
#define EU4_COUNTRY_HISTORY_DATE_H
#include "Leader/EU4Leader.h"
#include "Parser.h"

namespace EU4
{
class CountryHistoryDate: commonItems::parser
{
  public:
	explicit CountryHistoryDate(std::istream& theStream, const std::string& leaderClass);

	[[nodiscard]] const auto& getLeaders() const { return leaders; }
	[[nodiscard]] const auto& getDynasty() const { return dynasty; }
	[[nodiscard]] const auto& getRulerName() const { return rulerName; }
	[[nodiscard]] const auto& getMonarchName() const { return monarchName; }
	[[nodiscard]] const auto& getMonarchDynasty() const { return monarchDynasty; }
	[[nodiscard]] const auto& getMilestones() const { return milestones; }

  private:
	void registerKeys(const std::string& leaderClass);

	std::vector<Leader> leaders;
	std::string dynasty;	  // This is used to prep hoi4 export data with the last monarch dynasty.
	std::string rulerName; // ditto

	// For the history digest. Unlike the above these include rulers without a dynasty.
	std::string monarchName;
	std::string monarchDynasty;
	std::vector<std::pair<std::string, std::string>> milestones; // what changed, new value
};
} // namespace EU4

#endif // EU4_COUNTRY_HISTORY_DATE_H