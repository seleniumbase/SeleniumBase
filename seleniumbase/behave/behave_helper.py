"""Generating Gherkin-formatted code from the Recorder."""
import json


def jd(string):
    return json.dumps(string)


def generate_gherkin(srt_actions):
    sb_actions = []
    for action in srt_actions:
        if action[0] == "begin" or action[0] == "_url_":
            if "%" in action[2]:
                try:
                    from urllib.parse import unquote

                    action[2] = unquote(action[2], errors="strict")
                except Exception:
                    pass
            if '"' not in action[2]:
                sb_actions.append('Open "%s"' % action[2])
            elif "'" not in action[2]:
                sb_actions.append("Open '%s'" % action[2])
            else:
                sb_actions.append('Open "%s"' % action[2].replace('"', '\\"'))
        elif action[0] == "f_url":
            if "%" in action[2]:
                try:
                    from urllib.parse import unquote

                    action[2] = unquote(action[2], errors="strict")
                except Exception:
                    pass
            if '"' not in action[2]:
                sb_actions.append('Open if not "%s"' % action[2])
            elif "'" not in action[2]:
                sb_actions.append("Open if not '%s'" % action[2])
            else:
                sb_actions.append(
                    'Open if not "%s"' % action[2].replace('"', '\\"')
                )
        elif action[0] == "click":
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('Click "%s"' % selector)
            elif "'" not in selector:
                sb_actions.append("Click '%s'" % selector)
            else:
                sb_actions.append("Click %s" % jd(selector))
        elif action[0] == "dbclk":
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('Double click "%s"' % selector)
            elif "'" not in selector:
                sb_actions.append("Double click '%s'" % selector)
            else:
                sb_actions.append("Double click %s" % jd(selector))
        elif action[0] == "js_cl":
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('JS click "%s"' % selector)
            elif "'" not in selector:
                sb_actions.append("JS click '%s'" % selector)
            else:
                sb_actions.append("JS click %s" % jd(selector))
        elif action[0] == "js_ca":
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('JS click all "%s"' % selector)
            elif "'" not in selector:
                sb_actions.append("JS click all '%s'" % selector)
            else:
                sb_actions.append("JS click all %s" % jd(selector))
        elif action[0] == "jq_cl":
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('jQuery click "%s"' % selector)
            elif "'" not in selector:
                sb_actions.append("jQuery click '%s'" % selector)
            else:
                sb_actions.append("jQuery click %s" % jd(selector))
        elif action[0] == "jq_ca":
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('jQuery click all "%s"' % selector)
            elif "'" not in selector:
                sb_actions.append("jQuery click all '%s'" % selector)
            else:
                sb_actions.append("jQuery click all %s" % jd(selector))
        elif action[0] == "r_clk":
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('Context click "%s"' % selector)
            elif "'" not in selector:
                sb_actions.append("Context click '%s'" % selector)
            else:
                sb_actions.append("Context click %s" % jd(selector))
        elif action[0] == "canva":
            selector = action[1][0]
            p_x = int(action[1][1])
            p_y = int(action[1][2])
            if '"' not in selector:
                sb_actions.append(
                    'Click "%s" at (%s, %s)' % (selector, p_x, p_y)
                )
            elif "'" not in selector:
                sb_actions.append(
                    "Click '%s' at (%s, %s)" % (selector, p_x, p_y)
                )
            else:
                sb_actions.append(
                    "Click %s at (%s, %s)" % (jd(selector), p_x, p_y)
                )
        elif action[0] == "input":
            selector = action[1]
            text = action[2].replace("\n", "\\n")
            if '"' not in text and '"' not in selector:
                sb_actions.append('Type "%s" into "%s"' % (text, selector))
            elif "'" not in text and '"' not in selector:
                sb_actions.append('Type \'%s\' into "%s"' % (text, selector))
            elif '"' not in text and "'" not in selector:
                sb_actions.append('Type "%s" into \'%s\'' % (text, selector))
            elif "'" not in text and "'" not in selector:
                sb_actions.append("Type '%s' into '%s'" % (text, selector))
            else:
                sb_actions.append("Type %s into %s" % (jd(text), jd(selector)))
        elif action[0] == "js_ty":
            selector = action[1]
            text = action[2].replace("\n", "\\n")
            if '"' not in text and '"' not in selector:
                sb_actions.append('JS type "%s" in "%s"' % (text, selector))
            elif "'" not in text and '"' not in selector:
                sb_actions.append('JS type \'%s\' in "%s"' % (text, selector))
            elif '"' not in text and "'" not in selector:
                sb_actions.append('JS type "%s" in \'%s\'' % (text, selector))
            elif "'" not in text and "'" not in selector:
                sb_actions.append("JS type '%s' in '%s'" % (text, selector))
            else:
                sb_actions.append(
                    "JS type %s in %s" % (jd(text), jd(selector))
                )
        elif action[0] == "jq_ty":
            selector = action[1]
            text = action[2].replace("\n", "\\n")
            if '"' not in text and '"' not in selector:
                sb_actions.append(
                    'jQuery type "%s" in "%s"' % (text, selector)
                )
            elif "'" not in text and '"' not in selector:
                sb_actions.append(
                    'jQuery type \'%s\' in "%s"' % (text, selector)
                )
            elif '"' not in text and "'" not in selector:
                sb_actions.append(
                    'jQuery type "%s" in \'%s\'' % (text, selector)
                )
            elif "'" not in text and "'" not in selector:
                sb_actions.append(
                    "jQuery type '%s' in '%s'" % (text, selector)
                )
            else:
                sb_actions.append(
                    "jQuery type %s in %s" % (jd(text), jd(selector))
                )
        elif action[0] == "pkeys":
            selector = action[1]
            text = action[2].replace("\n", "\\n")
            if '"' not in text and '"' not in selector:
                sb_actions.append(
                    'Press keys "%s" in "%s"' % (text, selector)
                )
            elif "'" not in text and '"' not in selector:
                sb_actions.append(
                    'Press keys \'%s\' in "%s"' % (text, selector)
                )
            elif '"' not in text and "'" not in selector:
                sb_actions.append(
                    'Press keys "%s" in \'%s\'' % (text, selector)
                )
            elif "'" not in text and "'" not in selector:
                sb_actions.append(
                    "Press keys '%s' in '%s'" % (text, selector)
                )
            else:
                sb_actions.append(
                    "Press keys %s in %s" % (jd(text), jd(selector))
                )
        elif action[0] == "hover":
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('Hover "%s"' % selector)
            elif "'" not in selector:
                sb_actions.append("Hover '%s'" % selector)
            else:
                sb_actions.append("Hover %s" % jd(selector))
        elif action[0] == "e_mfa":
            selector = action[1]
            text = action[2].replace("\n", "\\n")
            if '"' not in selector and '"' not in text:
                sb_actions.append('Into "%s" do MFA "%s"' % (selector, text))
            elif '"' not in selector and "'" not in text:
                sb_actions.append('Into "%s" do MFA \'%s\'' % (selector, text))
            elif "'" not in selector and '"' not in text:
                sb_actions.append('Into \'%s\' do MFA "%s"' % (selector, text))
            elif "'" not in selector and "'" not in text:
                sb_actions.append("Into '%s' do MFA '%s'" % (selector, text))
            else:
                sb_actions.append(
                    "Into %s do MFA %s" % (jd(selector), jd(text))
                )
        elif action[0] == "h_clk":
            if '"' not in action[1] and '"' not in action[2]:
                sb_actions.append(
                    'Hover "%s" and click "%s"' % (action[1], action[2])
                )
            elif '"' not in action[1] and "'" not in action[2]:
                sb_actions.append(
                    'Hover "%s" and click \'%s\'' % (action[1], action[2])
                )
            elif "'" not in action[1] and '"' not in action[2]:
                sb_actions.append(
                    'Hover \'%s\' and click "%s"' % (action[1], action[2])
                )
            elif "'" not in action[1] and "'" not in action[2]:
                sb_actions.append(
                    "Hover '%s' and click '%s'" % (action[1], action[2])
                )
            else:
                sb_actions.append(
                    "Hover %s and click %s" % (jd(action[1]), jd(action[2]))
                )
        elif action[0] == "ddrop":
            if '"' not in action[1] and '"' not in action[2]:
                sb_actions.append(
                    'Drag "%s" into "%s"' % (action[1], action[2])
                )
            elif '"' not in action[1] and "'" not in action[2]:
                sb_actions.append(
                    'Drag "%s" into \'%s\'' % (action[1], action[2])
                )
            elif "'" not in action[1] and '"' not in action[2]:
                sb_actions.append(
                    'Drag \'%s\' into "%s"' % (action[1], action[2])
                )
            elif "'" not in action[1] and "'" not in action[2]:
                sb_actions.append(
                    "Drag '%s' into '%s'" % (action[1], action[2])
                )
            else:
                sb_actions.append(
                    "Drag %s into %s" % (jd(action[1]), jd(action[2]))
                )
        elif action[0] == "s_opt":
            selector = action[1]
            if '"' not in selector and '"' not in action[2]:
                sb_actions.append(
                    'Find "%s" and select "%s"' % (selector, action[2])
                )
            elif '"' not in selector and "'" not in action[2]:
                sb_actions.append(
                    'Find "%s" and select \'%s\'' % (selector, action[2])
                )
            elif "'" not in selector and '"' not in action[2]:
                sb_actions.append(
                    'Find \'%s\' and select "%s"' % (selector, action[2])
                )
            elif "'" not in selector and "'" not in action[2]:
                sb_actions.append(
                    "Find '%s' and select '%s'" % (selector, action[2])
                )
            else:
                sb_actions.append(
                    "Find %s and select %s" % (jd(selector), jd(action[2]))
                )
        elif action[0] == "set_v":
            selector = action[1]
            if '"' not in selector and '"' not in action[2]:
                sb_actions.append(
                    'Set value of "%s" to "%s"' % (selector, action[2])
                )
            elif '"' not in selector and "'" not in action[2]:
                sb_actions.append(
                    'Set value of "%s" to \'%s\'' % (selector, action[2])
                )
            elif "'" not in selector and '"' not in action[2]:
                sb_actions.append(
                    'Set value of \'%s\' to "%s"' % (selector, action[2])
                )
            elif "'" not in selector and "'" not in action[2]:
                sb_actions.append(
                    "Set value of '%s' to '%s'" % (selector, action[2])
                )
            else:
                sb_actions.append(
                    "Set value of %s to %s" % (jd(selector), jd(action[2]))
                )
        elif action[0] == "cho_f":
            selector = action[1]
            action[2] = action[2].replace("\\", "\\\\")
            if '"' not in selector and '"' not in action[2]:
                sb_actions.append(
                    'Into "%s" choose file "%s"' % (selector, action[2])
                )
            elif '"' not in selector and "'" not in action[2]:
                sb_actions.append(
                    'Into "%s" choose file \'%s\'' % (selector, action[2])
                )
            elif "'" not in selector and '"' not in action[2]:
                sb_actions.append(
                    'Into \'%s\' choose file "%s"' % (selector, action[2])
                )
            elif "'" not in selector and "'" not in action[2]:
                sb_actions.append(
                    "Into '%s' choose file '%s'" % (selector, action[2])
                )
            else:
                sb_actions.append(
                    "Into %s choose file %s" % (jd(selector), jd(action[2]))
                )
        elif action[0] == "sw_fr":
            method = "Switch to frame"
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('%s "%s"' % (method, selector))
            elif "'" not in selector:
                sb_actions.append("%s '%s'" % (method, selector))
            else:
                sb_actions.append("%s %s" % (method, jd(selector)))
        elif action[0] == "sw_dc":
            sb_actions.append("Switch to default content")
        elif action[0] == "sw_pf":
            sb_actions.append("Switch to parent frame")
        elif action[0] == "s_c_f":
            method = "Set content to frame"
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('%s "%s"' % (method, selector))
            elif "'" not in selector:
                sb_actions.append("%s '%s'" % (method, selector))
            else:
                sb_actions.append("%s %s" % (method, jd(selector)))
        elif action[0] == "s_c_d":
            nested = action[1]
            if nested:
                sb_actions.append("Set content to parent")
            else:
                sb_actions.append("Set content to default")
        elif action[0] == "sleep":
            sb_actions.append("Sleep for %s seconds" % action[1])
        elif action[0] == "wf_el":
            method = "Wait for element"
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('%s "%s"' % (method, selector))
            elif "'" not in selector:
                sb_actions.append("%s '%s'" % (method, selector))
            else:
                sb_actions.append(
                    "%s %s" % (method, jd(selector))
                )
        elif action[0] == "as_el":
            method = "Assert element"
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('%s "%s"' % (method, selector))
            elif "'" not in selector:
                sb_actions.append("%s '%s'" % (method, selector))
            else:
                sb_actions.append(
                    "%s %s" % (method, jd(selector))
                )
        elif action[0] == "as_ep":
            method = "Assert element present"
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('%s "%s"' % (method, selector))
            elif "'" not in selector:
                sb_actions.append("%s '%s'" % (method, selector))
            else:
                sb_actions.append(
                    "%s %s" % (method, jd(selector))
                )
        elif action[0] == "asenv":
            method = "Assert element not visible"
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('%s "%s"' % (method, selector))
            elif "'" not in selector:
                sb_actions.append("%s '%s'" % (method, selector))
            else:
                sb_actions.append(
                    "%s %s" % (method, jd(selector))
                )
        elif action[0] == "s_at_" or action[0] == "s_ats":
            start = "Find"
            selector = action[1][0]
            attribute = action[1][1]
            value = jd(action[1][2])
            if action[0] == "s_ats":
                start = "Find all"
            if '"' not in selector:
                sb_actions.append(
                    '%s "%s" and set %s to %s'
                    % (start, selector, attribute, value)
                )
            elif "'" not in selector:
                sb_actions.append(
                    "%s '%s' and set %s to %s"
                    % (start, selector, attribute, value)
                )
            else:
                sb_actions.append(
                    '%s %s and set %s to %s)'
                    % (start, jd(selector), attribute, value)
                )
        elif action[0] == "acc_a":
            sb_actions.append("Accept alert")
        elif action[0] == "dis_a":
            sb_actions.append("Dismiss alert")
        elif action[0] == "hi_li":
            method = "Highlight"
            selector = action[1]
            if '"' not in selector:
                sb_actions.append('%s "%s"' % (method, selector))
            elif "'" not in selector:
                sb_actions.append("%s '%s'" % (method, selector))
            else:
                sb_actions.append("%s %s" % (method, jd(selector)))
        elif action[0] == "as_lt":
            method = "Assert link text"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            elif "'" not in action[1]:
                sb_actions.append("%s '%s'" % (method, action[1]))
            else:
                sb_actions.append("%s %s" % (method, jd(action[1])))
        elif action[0] == "as_ti":
            method = "Assert title"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            elif "'" not in action[1]:
                sb_actions.append("%s '%s'" % (method, action[1]))
            else:
                sb_actions.append("%s %s" % (method, jd(action[1])))
        elif action[0] == "as_tc":
            method = "Assert title contains"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            elif "'" not in action[1]:
                sb_actions.append("%s '%s'" % (method, action[1]))
            else:
                sb_actions.append("%s %s" % (method, jd(action[1])))
        elif action[0] == "a_url":
            method = "Assert URL"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            elif "'" not in action[1]:
                sb_actions.append("%s '%s'" % (method, action[1]))
            else:
                sb_actions.append("%s %s" % (method, jd(action[1])))
        elif action[0] == "a_u_c":
            method = "Assert URL contains"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            elif "'" not in action[1]:
                sb_actions.append("%s '%s'" % (method, action[1]))
            else:
                sb_actions.append("%s %s" % (method, jd(action[1])))
        elif action[0] == "as_df":
            method = "Assert downloaded file"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            elif "'" not in action[1]:
                sb_actions.append("%s '%s'" % (method, action[1]))
            else:
                sb_actions.append("%s %s" % (method, jd(action[1])))
        elif action[0] == "do_fi":
            method = "Download file"
            file_url = jd(action[1][0])
            dest = jd(action[1][1])
            if not dest:
                sb_actions.append("%s %s to downloads" % (method, file_url))
            else:
                sb_actions.append("%s %s to %s" % (method, file_url, dest))
        elif action[0] == "as_at":
            selector = action[1][0]
            attribute = jd(action[1][1])
            value = jd(action[1][2])
            if ('"' not in selector) and value:
                sb_actions.append(
                    'In "%s" assert attribute/value %s/%s'
                    % (selector, attribute, value)
                )
            elif ('"' not in selector) and not value:
                sb_actions.append(
                    'In "%s" assert attribute %s'
                    % (selector, attribute)
                )
            elif ("'" not in selector) and value:
                sb_actions.append(
                    "In '%s' assert attribute/value %s/%s"
                    % (selector, attribute, value)
                )
            elif ("'" not in selector) and not value:
                sb_actions.append(
                    "In '%s' assert attribute %s"
                    % (selector, attribute)
                )
            else:
                sb_actions.append(
                    "In %s assert attribute %s"
                    % (jd(selector), attribute)
                )
        elif (
            action[0] == "as_te"
            or action[0] == "as_et"
            or action[0] == "astnv"
            or action[0] == "aetnv"
            or action[0] == "da_te"
            or action[0] == "da_et"
        ):
            import unicodedata

            action[1][0] = unicodedata.normalize("NFKC", action[1][0])
            action[1][0] = action[1][0].replace("\n", "\\n")
            action[1][0] = action[1][0].replace("\u00B6", "")
            text = action[1][0]
            selector = action[1][1]
            method = "Assert text"
            if action[0] == "as_et":
                method = "Assert exact text"
            elif action[0] == "astnv":
                method = "Assert text not visible"
            elif action[0] == "aetnv":
                method = "Assert exact text not visible"
            elif action[0] == "da_te":
                method = "Deferred assert text"
            elif action[0] == "da_et":
                method = "Deferred assert exact text"
            if selector != "html":
                if '"' not in text and '"' not in selector:
                    sb_actions.append(
                        '%s "%s" in "%s"'
                        % (method, text, selector)
                    )
                elif '"' not in text and "'" not in selector:
                    sb_actions.append(
                        '%s "%s" in \'%s\''
                        % (method, text, selector)
                    )
                elif "'" not in action[1] and '"' not in selector:
                    sb_actions.append(
                        '%s \'%s\' in "%s"'
                        % (method, text, selector)
                    )
                elif "'" not in action[1] and "'" not in selector:
                    sb_actions.append(
                        "%s '%s' in '%s'"
                        % (method, text, selector)
                    )
                else:
                    sb_actions.append(
                        "%s %s in %s"
                        % (method, jd(text), jd(selector))
                    )
            else:
                if '"' not in text:
                    sb_actions.append('%s "%s"' % (method, selector))
                elif "'" not in text:
                    sb_actions.append("%s '%s'" % (method, selector))
                else:
                    sb_actions.append("%s %s" % (method, jd(selector)))
        elif action[0] == "asnet":
            method = "Assert non-empty text in"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            elif "'" not in action[1]:
                sb_actions.append("%s '%s'" % (method, action[1]))
            else:
                sb_actions.append("%s %s" % (method, jd(action[1])))
        elif action[0] == "da_el":
            method = "Deferred assert element"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            elif "'" not in action[1]:
                sb_actions.append("%s '%s'" % (method, action[1]))
            else:
                sb_actions.append("%s %s" % (method, jd(action[1])))
        elif action[0] == "da_ep":
            method = "Deferred assert element present"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            elif "'" not in action[1]:
                sb_actions.append("%s '%s'" % (method, action[1]))
            else:
                sb_actions.append("%s %s" % (method, jd(action[1])))
        elif action[0] == "danet":
            method = "Deferred assert non-empty text in"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            elif "'" not in action[1]:
                sb_actions.append("%s '%s'" % (method, action[1]))
            else:
                sb_actions.append("%s %s" % (method, jd(action[1])))
        elif action[0] == "s_scr":
            method = "Save screenshot as"
            if '"' not in action[1]:
                sb_actions.append('%s "%s"' % (method, action[1]))
            else:
                sb_actions.append("%s '%s'" % (method, action[1]))
        elif action[0] == "ss_tf":
            if '"' not in action[2] and '"' not in action[1]:
                sb_actions.append(
                    'Save screenshot to "%s" as "%s"'
                    % (action[2], action[1])
                )
            elif '"' not in action[2] and "'" not in action[1]:
                sb_actions.append(
                    'Save screenshot to "%s" as \'%s\''
                    % (action[2], action[1])
                )
            elif "'" not in action[2] and '"' not in action[1]:
                sb_actions.append(
                    'Save screenshot to \'%s\' as "%s"'
                    % (action[2], action[1])
                )
            elif "'" not in action[2] and "'" not in action[1]:
                sb_actions.append(
                    "Save screenshot to '%s' as '%s'"
                    % (action[2], action[1])
                )
            else:
                sb_actions.append(
                    "Save screenshot to %s as %s"
                    % (jd(action[2]), jd(action[1]))
                )
        elif action[0] == "ss_tl":
            sb_actions.append("Save screenshot to logs")
        elif action[0] == "pdftl":
            sb_actions.append("Save as PDF to logs")
        elif action[0] == "spstl":
            sb_actions.append("Save page source to logs")
        elif action[0] == "sh_fc":
            sb_actions.append("Show file choosers")
        elif action[0] == "pr_da":
            sb_actions.append("Process deferred asserts")
        elif action[0] == "a_d_m":
            sb_actions.append("Activate Demo Mode")
        elif action[0] == "d_d_m":
            sb_actions.append("Deactivate Demo Mode")
        elif action[0] == "c_l_s":
            sb_actions.append("Clear Local Storage")
        elif action[0] == "c_s_s":
            sb_actions.append("Clear Session Storage")
        elif action[0] == "d_a_c":
            sb_actions.append("Delete all cookies")
        elif action[0] == "go_bk":
            sb_actions.append("Go back")
        elif action[0] == "go_fw":
            sb_actions.append("Go forward")
        elif action[0] == "c_box":
            method = "Check if unchecked"
            selector = action[1]
            if action[2] == "no":
                method = "Uncheck if checked"
            if '"' not in selector:
                sb_actions.append('%s "%s"' % (method, selector))
            elif "'" not in selector:
                sb_actions.append("%s '%s'" % (method, selector))
            else:
                sb_actions.append("%s %s" % (method, jd(selector)))
    return sb_actions
