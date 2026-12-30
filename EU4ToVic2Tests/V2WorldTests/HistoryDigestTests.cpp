#include "V2World/HistoryDigest/HistoryDigest.h"
#include "gtest/gtest.h"

TEST(V2World_HistoryDigestTests, quoteEscapesJson)
{
	EXPECT_EQ(R"("a \"b\" \\ c\u000a")", V2::HistoryDigest::quote("a \"b\" \\ c\n"));
}

TEST(V2World_HistoryDigestTests, quoteTakesWindows1252AndUTF8)
{
	EXPECT_EQ("\"\xC3\x89tienne\"", V2::HistoryDigest::quote("\xC9tienne"));
	EXPECT_EQ("\"\xC3\x89tienne\"", V2::HistoryDigest::quote("\xC3\x89tienne"));
}
