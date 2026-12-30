#include "Wars/EU4PastWar.h"
#include "gtest/gtest.h"

TEST(EU4World_EU4PastWarTests, primitivesDefaultToDefaults)
{
	std::stringstream input;
	const EU4::PastWar war(input);

	EXPECT_TRUE(war.getName().empty());
	EXPECT_FALSE(war.getStartDate());
	EXPECT_FALSE(war.getEndDate());
	EXPECT_TRUE(war.getAttackers().empty());
	EXPECT_TRUE(war.getDefenders().empty());
	EXPECT_EQ(EU4::PastWar::OUTCOME::Inconclusive, war.getOutcome());
	EXPECT_EQ(0, war.getBattleCount());
	EXPECT_FALSE(war.getGreatestLandBattle());
	EXPECT_FALSE(war.getGreatestNavalBattle());
	EXPECT_TRUE(war.getLosses().empty());
}

TEST(EU4World_EU4PastWarTests, warCanBeLoaded)
{
	std::stringstream input;
	input << "name=\"Silly War\"\n";
	input << "history={\n";
	input << "\t1700.1.2={ add_attacker=\"ULM\" }\n";
	input << "\t1700.1.2={ add_defender=\"FRA\" }\n";
	input << "\t1701.5.5={ battle={ name=\"Small\" location=1 result=no\n";
	input << "\t\tattacker={ infantry=1000 losses=10 country=\"ULM\" commander=\"\" }\n";
	input << "\t\tdefender={ infantry=1000 losses=20 country=\"FRA\" commander=\"\" } } }\n";
	input << "\t1702.5.5={ battle={ name=\"Big\" location=2 result=yes\n";
	input << "\t\tattacker={ cavalry=1000 losses=300 country=\"ULM\" commander=\"Hans\" }\n";
	input << "\t\tdefender={ infantry=1000 losses=900 country=\"FRA\" commander=\"Jean\" } } }\n";
	input << "\t1702.6.6={ battle={ name=\"Wet\" location=3 result=yes\n";
	input << "\t\tattacker={ heavy_ship=5 losses=1 country=\"ULM\" commander=\"\" }\n";
	input << "\t\tdefender={ galley=9 losses=9 country=\"FRA\" commander=\"\" } } }\n";
	input << "\t1703.7.7={ rem_attacker=\"ULM\" }\n";
	input << "}\n";
	input << "participants={ value=1.000 tag=\"ULM\" losses={ members={ 1 2 3 4 5 6 7 8 9 100 100 } } }\n";
	input << "original_attacker=\"ULM\"\n";
	input << "original_defender=\"FRA\"\n";
	input << "take_province={ type=\"take_province\" province=13 casus_belli=\"cb_conquest\" }\n";
	input << "outcome=2\n";
	const EU4::PastWar war(input);

	EXPECT_EQ("Silly War", war.getName());
	EXPECT_EQ(date("1700.1.2"), *war.getStartDate());
	EXPECT_EQ(date("1703.7.7"), *war.getEndDate());
	EXPECT_EQ(std::set<std::string>{"ULM"}, war.getAttackers());
	EXPECT_EQ(std::set<std::string>{"FRA"}, war.getDefenders());
	EXPECT_EQ("ULM", war.getOriginalAttacker());
	EXPECT_EQ("FRA", war.getOriginalDefender());
	EXPECT_EQ("cb_conquest", war.getCasusBelli());
	EXPECT_EQ(EU4::PastWar::OUTCOME::AttackersWon, war.getOutcome());
	EXPECT_EQ(3, war.getBattleCount());
	ASSERT_TRUE(war.getGreatestLandBattle());
	EXPECT_EQ("Big", war.getGreatestLandBattle()->name);
	EXPECT_EQ("Hans", war.getGreatestLandBattle()->attackingCommander);
	EXPECT_EQ(900, war.getGreatestLandBattle()->defenderLosses);
	EXPECT_TRUE(war.getGreatestLandBattle()->attackerWon);
	ASSERT_TRUE(war.getGreatestNavalBattle());
	EXPECT_EQ("Wet", war.getGreatestNavalBattle()->name);
	EXPECT_EQ(45, war.getLosses().at("ULM")); // ships don't count
}

TEST(EU4World_EU4PastWarTests, defendersCanWin)
{
	std::stringstream input;
	input << "outcome=3\n";
	const EU4::PastWar war(input);

	EXPECT_EQ(EU4::PastWar::OUTCOME::DefendersWon, war.getOutcome());
}
