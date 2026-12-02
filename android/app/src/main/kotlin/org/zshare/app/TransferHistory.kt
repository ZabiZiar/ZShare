package org.zshare.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.text.DateFormat
import java.util.Date

class TransferHistory(context: Context) {
    private val prefs = context.getSharedPreferences("transfer_history", Context.MODE_PRIVATE)

    @Synchronized fun record(name: String, direction: String) {
        val entries = entries()
        entries.put(JSONObject().put("name", name).put("direction", direction)
            .put("time", System.currentTimeMillis()))
        while (entries.length() > 100) entries.remove(0)
        prefs.edit().putString("entries", entries.toString()).apply()
    }

    @Synchronized fun recent(): List<String> {
        val entries = entries()
        val format = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
        return (entries.length() - 1 downTo 0).map { index ->
            val entry = entries.getJSONObject(index)
            val date = format.format(Date(entry.getLong("time")))
            "$date  •  ${entry.getString("direction")}  •  ${entry.getString("name")}"
        }
    }

    private fun entries() = JSONArray(prefs.getString("entries", "[]"))
}
