#ifndef EU4_PAST_WAR_H
#define EU4_PAST_WAR_H
#include "Date.h"
#include "Parser.h"
#include <map>
#include <optional>
#include <set>
#include <string>

namespace EU4
{
// A finished war (previous_war in the save). Nothing in the conversion depends on these, they are story material for the history digest.
class PastWar: commonItems::parser
{
  public:
	enum class OUTCOME
	{
		Inconclusive,
		AttackersWon,
		DefendersWon
	};

	struct Battle
	{
		date when;
		std::string name;
		int location = 0; // EU4 province
		bool attackerWon = false;
		std::string attacker; // tag
		std::string defender;
		std::string attackingCommander;
		std::string defendingCommander;
		int attackerLosses = 0; // men, or ships
		int defenderLosses = 0;
		bool naval = false;
	};

	explicit PastWar(std::istream& theStream);

	[[nodiscard]] const auto& getName() const { return name; }
	[[nodiscard]] const auto& getStartDate() const { return startDate; }
	[[nodiscard]] const auto& getEndDate() const { return endDate; }
	[[nodiscard]] const auto& getAttackers() const { return attackers; }
	[[nodiscard]] const auto& getDefenders() const { return defenders; }
	[[nodiscard]] const auto& getOriginalAttacker() const { return originalAttacker; }
	[[nodiscard]] const auto& getOriginalDefender() const { return originalDefender; }
	[[nodiscard]] const auto& getCasusBelli() const { return casusBelli; }
	[[nodiscard]] auto getOutcome() const { return outcome; }
	[[nodiscard]] auto getBattleCount() const { return battleCount; }
	[[nodiscard]] const auto& getGreatestLandBattle() const { return greatestLandBattle; }
	[[nodiscard]] const auto& getGreatestNavalBattle() const { return greatestNavalBattle; }
	[[nodiscard]] const auto& getLosses() const { return losses; }

  private:
	void registerKeys();
	void parseHistory(std::istream& theStream);
	void parseBattle(const date& when, std::istream& theStream);
	void parseParticipant(std::istream& theStream);

	std::string name;
	std::optional<date> startDate;
	std::optional<date> endDate;
	std::set<std::string> attackers;
	std::set<std::string> defenders;
	std::string originalAttacker;
	std::string originalDefender;
	std::string casusBelli;
	OUTCOME outcome = OUTCOME::Inconclusive;
	int battleCount = 0;
	std::optional<Battle> greatestLandBattle;
	std::optional<Battle> greatestNavalBattle;
	std::map<std::string, int> losses; // tag, soldiers lost to battle and attrition
};
} // namespace EU4

#endif // EU4_PAST_WAR_H
