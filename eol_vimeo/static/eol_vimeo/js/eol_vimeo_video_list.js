require(
    [
        "domReady!",
        "jquery",
        "js/views/video/transcripts/editor"
    ],
    function(doc, $, Editor) {
        var config = JSON.parse(document.getElementById("basic-vimeo-config").textContent);
        var html_id = config.htmlId; // this is block_id hash
        var tabName = config.tabName;
        var eol_video_list = config.eol_video_list;
        var transcripts = new Editor({el: $('#editor-tab-'+html_id).find('.basic_metadata_edit')});
        var storage = TabsEditingDescriptor.getStorage();

        TabsEditingDescriptor.Model.addModelUpdate(
            html_id,
            tabName,
            function () {
                // Advanced, Save
                metadataEditor = storage.MetadataEditor;

                if (metadataEditor) {
                    transcripts.syncAdvancedTab(metadataEditor.collection, metadataEditor);
                }
            }
        );

        TabsEditingDescriptor.Model.addOnSwitch(
            html_id,
            tabName,
            function () {
                // Basic
                metadataEditor = storage.MetadataEditor;

                if (metadataEditor) {
                    transcripts.syncBasicTab(metadataEditor.collection, metadataEditor);
                }
            }
        );

        const editor_container = transcripts.$el;
        const video_url_view = transcripts.settingsView.views.video_url; // este campo es el html5_sources

        function setFieldValue(view, value) {
            view.model.attributes.value = value;
            view.model.attributes.explicitly_set = true;
            view.model.changed.value = value;
            transcripts.handleFieldChanged();
        }
        
        // video_url_input is the input field of the video url
        const video_url_input = $('#'+video_url_view.uniqueId);
        // create video select
        editor_container.find('ul.list-input.settings-list').prepend(`
            <li class="field comp-setting-entry metadata_entry">
                <div class="wrapper-comp-setting">
                <label class="label setting-label">`+gettext("Select a video")+`</label>
                    <select id="eol-video-${html_id}">
                        <option value="">`+gettext("External video link")+`</option>
                    </select>
                    <span class="tip setting-help">
                        `+gettext("Select a video previously uploaded to the course or insert an external link in the corresponding field.")+`
                    </span>
                </div>
            </li>
        `);

        // Create video options (the value is only used inside the selector, it is not saved in the block)
        var selected_video_url = video_url_view.model.get('value').length == 1 ? video_url_view.model.get('value')[0] : "";
        eol_video_list.forEach(video => {
            $(`#eol-video-${html_id}`).append(
                $('<option>', {
                    value: video.url_vimeo,
                    selected: selected_video_url == video.url_vimeo
                }).text(video.display_name)
            );
            if (selected_video_url == video.url_vimeo){
                // Only make the html5_sources input readonly if the option selected is not the first
                video_url_input.prop('readonly', true);
            }
        });
        
        // Thumbnail update button
        // TODO: move thumbnail update logic to the video upload view
        // extractVimeoIdFromUrl come from eol_vimeo_poster.js
        const utils = window.EolVimeoUtils;
        // create html thumbnail start as hide
        thumbnail_editor_html = `
        <li class="field comp-setting-entry metadata_entry is-set is-hidden" id="eol-update-thumbnail-${html_id}-container">
            <div class="wrapper-comp-setting">
                <label class="label setting-label">`+gettext("Update thumbnail from Vimeo")+`</label>
                <button id="eol-update-${html_id}" class="action setting-upload update-vimeo" type="button" data-tooltip="`+gettext("Update")+`" value="`+gettext("Update")+`">`+gettext("Update")+`</button>
            </div>
            <span class="tip setting-help">
                <div id="ui-loading-update" class="ui-loading is-hidden">
                    <p>
                        <span class="spin"><span class="icon fa fa-refresh" aria-hidden="true"></span></span>
                        <span class="copy">`+gettext("Updating")+`</span>
                    </p>
                </div>
            </span>
            <span id="eol-update-response" class="tip setting-help"></span>
        </li>
        `
        // add thumbnail picture
        editor_container.find('ul.list-input.settings-list').append(thumbnail_editor_html);
        // thumbnail_editor_container is the container of the update thumbnail button
        const thumbnail_editor_container = editor_container.find('#eol-update-thumbnail-' + html_id + '-container');
        // Show the update thumbnail button if the selected_video_url is from Vimeo
        thumbnail_editor_container.hide();
        if (selected_video_url && utils.extractVimeoIdFromUrl(selected_video_url)) {
            thumbnail_editor_container.show();
        }

        // Detect change in video selector
        $('#eol-video-' + html_id).on('change', function(e) {
            // Lock the video url input when a video is selected
            if (e.target.value != "") {
                video_url_input.prop('readonly', true);
                // Save the vimeo url in html5_sources (video_url field)
                setFieldValue(video_url_view, [e.target.value]);
                thumbnail_editor_container.show();
            }
            else{
                video_url_input.prop('readonly', false);
                setFieldValue(video_url_view, []);
                thumbnail_editor_container.hide();
            }
            video_url_input.val(e.target.value);
            video_url_input.trigger('change');
        })

        function updateVimeoThumb(vimeo_id) {
            if (!vimeo_id) {return Promise.resolve('');}
            const options = {
                method: 'GET',
                credentials: 'same-origin',
                headers: { 'Accept': 'application/json' }
            };
            return fetch('/eolvimeo/update_thumbnail/' + encodeURIComponent(vimeo_id), options)
                .then(function (response) { return response.ok ? response.json() : {}; })
                .then(function (data) { return data.result === 'success'; })
                .catch(function () { return ''; });
        }
        // Add update thumbnail function: forces the refresh from Vimeo and saves it in EolVimeoVideo
        $('#eol-update-' + html_id).bind('click', function(e) {
            const vimeo_id = utils.extractVimeoIdFromUrl(video_url_view.model.get('value').at(0));
            const button = e.currentTarget;
            $('#ui-loading-update').show();
            $('#eol-update-response').text('');
            button.disabled = true;
            updateVimeoThumb(vimeo_id).then(function (success) {
                if (success) {
                    $('#eol-update-response').text(gettext("Update thumbnail from Vimeo"));
                }
                else {
                    $('#eol-update-response').text(gettext("There was an error updating the thumbnail."));
                }
                $('#ui-loading-update').hide();
                button.disabled = true;
            });
        });
    }
);
