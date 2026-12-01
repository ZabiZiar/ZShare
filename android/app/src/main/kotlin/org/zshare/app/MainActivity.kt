package org.zshare.app

import android.app.Activity
import android.os.Bundle
import android.content.Intent
import android.graphics.Color
import android.widget.*
import android.view.Gravity

class MainActivity : Activity() {
    private lateinit var status: TextView
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(32, 48, 32, 32)
            setBackgroundColor(Color.rgb(15,23,42))
        }
        layout.addView(TextView(this).apply {
            text = "ZShare"
            textSize = 36f
            setTextColor(Color.WHITE)
        })
        layout.addView(TextView(this).apply {
            text = "Offline file sharing • Development preview"
            setTextColor(Color.LTGRAY)
        })
        status = TextView(this).apply {
            text = "Secure pairing and transfer UI are not connected yet."
            setTextColor(Color.WHITE)
            setPadding(0,32,0,32)
        }
        layout.addView(status)
        layout.addView(Button(this).apply {
            text = "Select file"
            setOnClickListener {
                startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "*/*"
                }, 10)
            }
        })
        setContentView(layout)
    }
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode,resultCode,data)
        if (requestCode == 10 && resultCode == RESULT_OK && data?.data != null) {
            status.text = "File selected. Transfer is unavailable until secure pairing is integrated."
        }
    }
}
