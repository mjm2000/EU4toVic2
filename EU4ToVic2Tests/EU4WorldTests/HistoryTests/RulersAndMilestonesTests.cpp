#include "History/CountryHistory.h"
#include "gtest/gtest.h"

TEST(EU4World_CountryHistoryTests, rulersAreRecordedHoweverTheyCameToPower)
{
	std::stringstream input;
	input << "1440.1.1={ monarch={ name=\"Friedrich II\" dynasty=\"von Hohenzollern\" religion=catholic } }\n";
	input << "1450.1.1={ heir={ name=\"Albrecht\" dynasty=\"von Hohenzollern\" } }\n";
	input << "1470.1.1={ monarch_heir={ name=\"Albrecht III\" dynasty=\"von Hohenzollern\" } }\n";
	input << "1480.1.1={ monarch_consort={ name=\"Anna\" dynasty=\"von Sachsen\" } }\n";
	input << "1490.1.1={ monarch={ name=\"Elected Ernst\" } }\n";
	const EU4::CountryHistory history(input);

	ASSERT_EQ(4, history.getRulers().size());
	EXPECT_EQ("Friedrich II", history.getRulers()[0].name);
	EXPECT_EQ("von Hohenzollern", history.getRulers()[0].dynasty);
	EXPECT_EQ("Albrecht III", history.getRulers()[1].name);
	EXPECT_EQ(date("1470.1.1"), history.getRulers()[1].since);
	EXPECT_EQ("Anna (regent)", history.getRulers()[2].name);
	EXPECT_EQ("Elected Ernst", history.getRulers()[3].name);
	EXPECT_TRUE(history.getRulers()[3].dynasty.empty());
}

TEST(EU4World_CountryHistoryTests, milestonesAreRecordedButNotTheReligionOfRulers)
{
	std::stringstream input;
	input << "religion=catholic\n";
	input << "1440.1.1={ monarch={ name=\"Friedrich II\" religion=orthodox } }\n";
	input << "1586.3.1={ changed_tag_from=BRA religion=protestant }\n";
	const EU4::CountryHistory history(input);

	ASSERT_EQ(2, history.getMilestones().size());
	EXPECT_EQ("changed_tag_from", history.getMilestones()[0].change);
	EXPECT_EQ("BRA", history.getMilestones()[0].value);
	EXPECT_EQ("protestant", history.getMilestones()[1].value);
}
