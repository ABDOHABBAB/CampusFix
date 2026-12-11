#pragma once
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#include "json.hpp"
#include "sqlite3.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using Json = nlohmann::json;
using namespace std::string_literals;

struct HttpError : std::runtime_error {
    int status;
    HttpError(int status, const std::string& message) : std::runtime_error(message), status(status) {}
};
inline void require(bool condition, const std::string& message, int status = 400) {
    if (!condition) throw HttpError(status, message);
}
inline std::string read_file(const std::filesystem::path& path) {
    std::ifstream input(path, std::ios::binary);
    if (!input) throw std::runtime_error("Cannot read " + path.string());
    return {std::istreambuf_iterator<char>(input), {}};
}
inline std::string lower(std::string value) {
    for (auto& c : value) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return value;
}
inline std::string trim(const std::string& value) {
    const auto begin = value.find_first_not_of(" \r\n\t");
    if (begin == std::string::npos) return {};
    return value.substr(begin, value.find_last_not_of(" \r\n\t") - begin + 1);
}
inline std::string str(const Json& value, const std::string& key, const std::string& fallback = {}) {
    const auto it = value.find(key);
    return it != value.end() && it->is_string() ? it->get<std::string>() : fallback;
}
inline int integer(const Json& value, const std::string& key, int fallback = 0) {
    const auto it = value.find(key);
    if (it == value.end()) return fallback;
    if (it->is_number_integer()) return it->get<int>();
    if (it->is_string()) {
        try {
            const auto text = it->get<std::string>();
            size_t parsed = 0;
            const int number = std::stoi(text, &parsed);
            if (parsed == text.size()) return number;
        } catch (const std::exception&) {}
    }
    return fallback;
}
inline std::string field(const Json& value, const std::string& key, const std::string& label, size_t max) {
    const auto text = trim(str(value, key));
    require(!text.empty() && text.size() <= max, label + " is required and must be at most " + std::to_string(max) + " characters.");
    return text;
}
inline std::string option(const Json& value, const std::string& key, const std::vector<std::string>& choices) {
    const auto selected = str(value, key);
    require(std::find(choices.begin(), choices.end(), selected) != choices.end(), "Choose a valid " + key + ".");
    return selected;
}
inline std::string hex(const std::vector<unsigned char>& bytes) {
    constexpr auto digits = "0123456789abcdef";
    std::string output;
    for (auto byte : bytes) { output += digits[byte >> 4]; output += digits[byte & 15]; }
    return output;
}
inline std::string random_token(size_t size = 32) {
    std::vector<unsigned char> bytes(size);
    if (BCryptGenRandom(nullptr, bytes.data(), static_cast<ULONG>(size), BCRYPT_USE_SYSTEM_PREFERRED_RNG) != 0)
        throw std::runtime_error("Windows entropy provider failed.");
    return hex(bytes);
}
inline std::string password_hash(const std::string& password, const std::string& salt) {
    BCRYPT_ALG_HANDLE provider = nullptr;
    if (BCryptOpenAlgorithmProvider(&provider, BCRYPT_SHA256_ALGORITHM, nullptr, BCRYPT_ALG_HANDLE_HMAC_FLAG) != 0)
        throw std::runtime_error("Windows password hash provider failed.");
    std::vector<unsigned char> digest(32);
    auto bytes = [](const std::string& text) { return reinterpret_cast<PUCHAR>(const_cast<char*>(text.data())); };
    const auto result = BCryptDeriveKeyPBKDF2(provider, bytes(password), static_cast<ULONG>(password.size()),
        bytes(salt), static_cast<ULONG>(salt.size()), 600000, digest.data(), static_cast<ULONG>(digest.size()), 0);
    BCryptCloseAlgorithmProvider(provider, 0);
    if (result != 0) throw std::runtime_error("Windows password derivation failed.");
    return "pbkdf2-sha256$" + salt + "$" + hex(digest);
}
inline bool verifies(const std::string& password, const std::string& stored) {
    const size_t split = stored.find('$', 14);
    if (!stored.starts_with("pbkdf2-sha256$") || split == std::string::npos || password.size() > 128) return false;
    const auto expected = password_hash(password, stored.substr(14, split - 14));
    if (expected.size() != stored.size()) return false;
    unsigned difference = 0;
    for (size_t i = 0; i < stored.size(); ++i) difference |= expected[i] ^ stored[i];
    return difference == 0;
}

class Database {
    sqlite3* database = nullptr;
    using Statement = std::unique_ptr<sqlite3_stmt, decltype(&sqlite3_finalize)>;
    Statement prepared(const std::string& sql, const std::vector<Json>& arguments) {
        sqlite3_stmt* raw = nullptr;
        if (sqlite3_prepare_v2(database, sql.c_str(), -1, &raw, nullptr) != SQLITE_OK) fail();
        Statement statement(raw, &sqlite3_finalize);
        if (sqlite3_bind_parameter_count(raw) != static_cast<int>(arguments.size()))
            throw std::runtime_error("SQL argument count for " + sql);
        for (size_t i = 0; i < arguments.size(); ++i) {
            const auto& value = arguments[i];
            const int index = static_cast<int>(i + 1);
            int result = SQLITE_OK;
            if (value.is_null()) result = sqlite3_bind_null(raw, index);
            else if (value.is_boolean()) result = sqlite3_bind_int(raw, index, value.get<bool>());
            else if (value.is_number_integer()) result = sqlite3_bind_int64(raw, index, value.get<sqlite3_int64>());
            else if (value.is_number_float()) result = sqlite3_bind_double(raw, index, value.get<double>());
            else if (value.is_binary()) {
                const auto& bytes = value.get_binary();
                result = sqlite3_bind_blob(raw, index, bytes.data(), static_cast<int>(bytes.size()), SQLITE_TRANSIENT);
            } else {
                const auto string = value.is_string() ? value.get<std::string>() : value.dump();
                result = sqlite3_bind_text(raw, index, string.data(), static_cast<int>(string.size()), SQLITE_TRANSIENT);
            }
            if (result != SQLITE_OK) fail();
        }
        return statement;
    }
    [[noreturn]] void fail() {
        if (sqlite3_errcode(database) == SQLITE_CONSTRAINT) throw HttpError(409, "The change conflicts with existing records.");
        throw std::runtime_error(sqlite3_errmsg(database));
    }
public:
    explicit Database(const std::filesystem::path& path) {
        if (sqlite3_open(path.string().c_str(), &database) != SQLITE_OK) {
            const std::string message = sqlite3_errmsg(database);
            sqlite3_close(database);
            throw std::runtime_error(message);
        }
        sqlite3_busy_timeout(database, 5000);
        exec("PRAGMA foreign_keys=ON; PRAGMA journal_mode=WAL;");
    }
    Database(const Database&) = delete;
    ~Database() { sqlite3_close(database); }
    void exec(const std::string& sql) {
        if (sqlite3_exec(database, sql.c_str(), nullptr, nullptr, nullptr) != SQLITE_OK) fail();
    }
    Json query(const std::string& sql, const std::vector<Json>& arguments = {}) {
        auto statement = prepared(sql, arguments);
        Json rows = Json::array();
        int result;
        while ((result = sqlite3_step(statement.get())) == SQLITE_ROW) {
            Json row = Json::object();
            for (int column = 0; column < sqlite3_column_count(statement.get()); ++column) {
                const char* key = sqlite3_column_name(statement.get(), column);
                switch (sqlite3_column_type(statement.get(), column)) {
                case SQLITE_INTEGER: row[key] = sqlite3_column_int64(statement.get(), column); break;
                case SQLITE_FLOAT: row[key] = sqlite3_column_double(statement.get(), column); break;
                case SQLITE_TEXT: row[key] = reinterpret_cast<const char*>(sqlite3_column_text(statement.get(), column)); break;
                case SQLITE_BLOB: {
                    const auto* first = static_cast<const unsigned char*>(sqlite3_column_blob(statement.get(), column));
                    const auto size = sqlite3_column_bytes(statement.get(), column);
                    std::vector<unsigned char> bytes;
                    if (size) bytes.assign(first, first + size);
                    row[key] = Json::binary(std::move(bytes));
                    break;
                }
                default: row[key] = nullptr;
                }
            }
            rows.push_back(std::move(row));
        }
        if (result != SQLITE_DONE) fail();
        return rows;
    }
    Json one(const std::string& sql, const std::vector<Json>& arguments = {}) {
        auto rows = query(sql, arguments);
        return rows.empty() ? Json{} : rows.front();
    }
    int write(const std::string& sql, const std::vector<Json>& arguments = {}) {
        query(sql, arguments);
        return static_cast<int>(sqlite3_last_insert_rowid(database));
    }
};

class Transaction {
    Database& db;
    bool active = true;
public:
    explicit Transaction(Database& db) : db(db) { db.exec("BEGIN IMMEDIATE"); }
    ~Transaction() { if (active) { try { db.exec("ROLLBACK"); } catch (...) {} } }
    void commit() { db.exec("COMMIT"); active = false; }
};
