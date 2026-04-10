#include <iostream>
#include <unordered_map>
#include <regex>
#include <string>
#include <vector>
#include <algorithm>

int main() {
    // اقرأ النص من stdin
    std::string text((std::istreambuf_iterator<char>(std::cin)),
                      std::istreambuf_iterator<char>());

    std::unordered_map<std::string, int> freq;

    // كلمات إنجليزية طولها 4+ (هذا اللي طلبته)
    std::regex word_regex("[A-Za-z]{4,}");

    for (auto it = std::sregex_iterator(text.begin(), text.end(), word_regex);
         it != std::sregex_iterator(); ++it) {

        std::string w = it->str();
        std::transform(w.begin(), w.end(), w.begin(), [](unsigned char c){ return std::tolower(c); });
        freq[w]++;
    }

    // اطبع: word<TAB>freq
    for (const auto& p : freq) {
        std::cout << p.first << "\t" << p.second << "\n";
    }

    return 0;
}
