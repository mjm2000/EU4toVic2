#ifndef EU4_COUNTRY_HISTORY_H
#define EU4_COUNTRY_HISTORY_H
#include "Date.h"
#include "Leader/EU4Leader.h"
#include "Parser.h"

namespace EU4
{
struct Ruler
{
	date since;
	std::string name;
	std::string dynasty;
};
struct Milestone
{
	date when;
	std::string change;
	std::string value;
};

class CountryHistory: commonItems::parser
{
  public:
	explicit CountryHistory(std::istream& theStream);

	[[nodiscard]] const auto& getLeaders() const { return leaders; }
	[[nodiscard]] const auto& getDynasty() const { return dynasty; }
	[[nodiscard]] const auto& getRulerName() const { return rulerName; }
	[[nodiscard]] const auto& getPrimaryCulture() const { return primaryCulture; }
	[[nodiscard]] const auto& getReligion() const { return religion; }
	[[nodiscard]] const auto& getRulers() const { return rulers; }
	[[nodiscard]] const auto& getMilestones() const { return milestones; }

  private:
	void registerKeys();

	std::vector<Leader> leaders;
	std::string dynasty;
	std::string rulerName;
	std::string religion;
	std::string primaryCulture;
	std::vector<Ruler> rulers;
	std::vector<Milestone> milestones;
};
} // namespace EU4

#endif // EU4_COUNTRY_HISTORY_H