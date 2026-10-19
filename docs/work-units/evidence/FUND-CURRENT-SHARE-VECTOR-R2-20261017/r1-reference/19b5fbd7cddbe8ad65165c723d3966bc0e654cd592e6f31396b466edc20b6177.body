/**
 * Created By salman on 2021/1/18
 * move HTML Script To JSFile
 * add pages Tab event
 */

var dividendDataUrl = "/fund/profitschema/profitschema.xml";
var sellDataUrl = "/images/sales/index_3396.xml";

//var pageCount=0;
//var pageIndex=0;
// var nCount = 0;
// //排序
// var sorter = null;
// var seriesData = [];
// var xAxisData = [];
// var fund7Xml = "/images/week/net_value_week.xml";
// var his30xml = "/images/month/net_value_his30.xml";
// var his180xml = "/images/half/net_value_his180.xml";
// var his365xml = "/images/year/net_value_his365.xml";
// var dataURL = fund7Xml;
// initData(dataURL, {
//     oldDate: 31,
//     type: 1
// });
// $("#txtBeginDate").val(daysSub(30));
// $("#txtEndDate").val(new Date().formatDate("yyyy-MM-dd"));
// $(document).ready(function () {
//     $('input[type=radio][name=type]').change(function () {
//         if (this.value == 5) {
//             $("#gobtn").attr('disabled', false).css("display", "");
//         } else {
//             $("#gobtn").attr('disabled', true).css("display", "none");
//         }
//
//     });
// });

/**
 * 获取销售机构列表
 */
function getSellInstitutionList() {
    $.ajax({
        type: "POST",
        url: sellDataUrl,
        dataType: "xml",
        success: function (data) {
            var xmlDoc = $(data);
            drawSellInstitutionList(xmlDoc);
        },
        error: function (jqXHR, textStatus, errorThrown) {
            if (textStatus == "timeout") {
                console.log("超时了");
                realDay1 = "";
                $("#mainDiv").html('<span class=noEtf>暂无数据</span>');
            } else {
                realDay1 = "";
                $("#mainDiv").html('<span class=noEtf>暂无数据</span>');
            }
        }
    });
}

/**
 * 绘制销售机构列表HTML
 * @param xmlDoc
 */
function drawSellInstitutionList(xmlDoc) {
    var $this = xmlDoc.find("sale");
    $this = $this.filter(function (index) {
        var fundcode1 = $(this).attr('fundcode');
        if (currentFundCode === "370010A" || currentFundCode === "370010B") {
            currentFundCode = "370010"
        }
        return fundcode1 === currentFundCode;
    });
    var $html = $("#sellInstitutionList");
    $html.empty();
    var dxhtmlArr = [];
    $this.each(function (index) {
        dxhtmlArr.push('<tr><td>' + (index + 1) + '</td>');
        dxhtmlArr.push('<td>' + $(this).attr("saledesc") + '</td>');
        // dxhtmlArr.push('<td>' + $(this).attr("address") + '</td>');
        dxhtmlArr.push('<td>' + $(this).attr("website") + '</td>');
        dxhtmlArr.push('<td>' + $(this).attr("phone") + '</td>');
        dxhtmlArr.push('</tr>');
    });
    $html.html(dxhtmlArr.join(''));
}


/**
 * 获取分红数据
 */
function getDividendData() {
    $.ajax({
        type: "POST",
        url: dividendDataUrl,
        cache: false,
        timeout: 30000,
        dataType: "xml",
        success: function (data) {
            var xmlDoc = $(data);
            drawDividendList(xmlDoc);
        },
        error: function (jqXHR, textStatus) {
            if (textStatus === "timeout") {
                console.log("超时了");
            }
        }
    });
}

/**
 * 绘制分红列表
 * @param xmlDoc
 */
function drawDividendList(xmlDoc) {
    $("#dividendList").empty();
    var htmlArr = [];
    $(xmlDoc).find("fundBonu").each(function () {
        var fund = $(this);
        if (null == currentFundCode || "" == currentFundCode) {
            fundCode = "378010";
        }
        var _fundCode = fund.attr("FundCode");
        if (_fundCode != currentFundCode) {
            return true;//跳出当前循环
        }
        var FundNum = fund.attr("FundNum");
        var FundName = fund.attr("FundName");
        var RegisterDate = fund.attr("RegisterDate");
        var ReinvestDate = fund.attr("ReinvestDate");
        var DistributeDate = fund.attr("DistributeDate");
        var UnitProfit = fund.attr("UnitProfit");
        htmlArr.push("<tr>");
        htmlArr.push("<td bgcolor='#FFFFFF' align='center'>");
        htmlArr.push(FundNum);
        htmlArr.push("</td>");
        htmlArr.push("<td bgcolor='#FFFFFF' align='center'>");
        htmlArr.push(FundName);
        htmlArr.push("</td><td bgcolor='#FFFFFF' align='center'>");
        htmlArr.push(RegisterDate);
        htmlArr.push("</td><td bgcolor='#FFFFFF' align='center'>");
        htmlArr.push(ReinvestDate);
        htmlArr.push("</td><td bgcolor='#FFFFFF' align='center'>");
        htmlArr.push(DistributeDate);
        htmlArr.push("</td><td bgcolor='#FFFFFF' align='center'>");
        htmlArr.push(UnitProfit);
        htmlArr.push("</td></tr>");
    });
    if (htmlArr.length > 0) {
        $("#dividendList").append(htmlArr.join(''));
    } else {
        $("#dividendList").html("<tr><td bgcolor='#FFFFFF' colspan='6'>该基金无分红记录！</td></tr>");
    }
}


$(function () {
    if (currentFundCode === "515770") {
        getSellInstitutionList();
    }
    getDividendData();

    function getQueryString(name) {
        var reg = new RegExp("(^|&)" + name + "=([^&]*)(&|$)", "i");
        var r = window.location.search.substr(1).match(reg);
        if (r != null) return decodeURI(r[2]);
        return '';
    };
    var enterId = getQueryString('enterId');
    console.log(enterId)
    if (enterId == 0) {
        $('.fundkind>li').eq(0).addClass('active').siblings().removeClass('active');
        $('.fund_content>li').eq(0).addClass('active').siblings().removeClass('active');
    } else if (enterId == 1) {
        $('.fundkind>li').eq(1).addClass('active').siblings().removeClass('active');
        $('.fund_content>li').eq(1).addClass('active').siblings().removeClass('active');
    } else if (enterId == 2) {
        $('.fundkind>li').eq(2).addClass('active').siblings().removeClass('active');
        $('.fund_content>li').eq(2).addClass('active').siblings().removeClass('active');
    } else if (enterId == 3) {
        $('.fundkind>li').eq(3).addClass('active').siblings().removeClass('active');
        $('.fund_content>li').eq(3).addClass('active').siblings().removeClass('active');
    } else if (enterId == 4) {
        $('.fundkind>li').eq(4).addClass('active').siblings().removeClass('active');
        $('.fund_content>li').eq(4).addClass('active').siblings().removeClass('active');
    } else if (enterId == 5) {
        $('.fundkind>li').eq(5).addClass('active').siblings().removeClass('active');
        $('.fund_content>li').eq(5).addClass('active').siblings().removeClass('active');
    }
});

function woaicssq(num) {
    if (num == 2) {
        document.getElementById("containerOne").style.display = "none";
        document.getElementById("containerTwo").style.display = "block";
        document.getElementById("chartPerformaceName").style.color = "#474747";
        document.getElementById("chartNavName").style.color = "#E8810D";
        document.getElementById("yjzs").style.display = "none";
        document.getElementById("jzzs").style.display = "block";
    } else {
        document.getElementById("containerOne").style.display = "block";
        document.getElementById("containerTwo").style.display = "none";
        document.getElementById("chartPerformaceName").style.color = "#E8810D";
        document.getElementById("chartNavName").style.color = "#474747";
        document.getElementById("yjzs").style.display = "block";
        document.getElementById("jzzs").style.display = "none";
    }
}

// 加载数据样式
function insertItem(data) {
    //return "<div class='zhanhu_list'><a href=\"" + $(data).attr('url') + "\" title=\"" + $(data).attr('title') + "\" target=\"_blank\">" + $(data).attr('title') + "</a></div>";
    return "<li><a target='_blank' href='" + $(data).attr('url') + "'>" + $(data).attr('title') + "</a><span>" + $(data).attr('time') + "</span> </li>";
}

function changeType(type) {
    // if (currentFundCode === "515770") {
    //     getSellInstitutionList();
    // } else {
    //     if (type == '1') {
    //         $('.xswd_data').show();
    //         $('.dxjg_data').hide();
    //         $('.xswd').addClass('active');
    //         $('.dxjg').removeClass('active');
    //     } else {
    //         getSellInstitutionList();
    //         $('.dxjg_data').show();
    //         $('.xswd_data').hide();
    //         $('.dxjg').addClass('active');
    //         $('.xswd').removeClass('active');
    //     }
    // }
    if (type == '1') {
        $('.xswd_data').show();
        $('.dxjg_data').hide();
        $('.xswd').addClass('active');
        $('.dxjg').removeClass('active');
    } else {
        getSellInstitutionList();
        $('.dxjg_data').show();
        $('.xswd_data').hide();
        $('.dxjg').addClass('active');
        $('.xswd').removeClass('active');
    }
}

// 换页
function PageObj(boxDom, prevDom, nextDom) {
    this.firstDom = '<li data-flag="1">1</li>';
    this.endDom = '<li data-flag="33">33</li>';
    this.moreDom = '<li class="more_page">...</li>';
    this.curPage = 1;
    this.endPage = 33;
    this.init = function () {
        this.changePage();
        this.updateDom();
        this.prevPage();
        this.nextPage();
    }
    this.changePage = function () {
        var that = this;
        $(boxDom + ' li').on('click', function (e) {
            that.curPage = parseInt($(this).attr('data-flag'));
            if (isNaN(that.curPage)) return false;
            $(this).addClass('active').siblings().removeClass('active');
            $(prevDom).removeClass('active');
            $(nextDom).removeClass('active');
            if (that.curPage > 1) {
                $(prevDom).show();
            } else if (that.curPage == 1) {
                $(prevDom).hide();
            }

            if (that.curPage == that.endPage) {
                $(nextDom).hide();
            } else {
                $(nextDom).show();
            }

            that.updateDom();
        });
    };
    this.prevPage = function () {
        var that = this;
        $(prevDom).on('click', function () {
            if (that.curPage <= 1) return false;
            that.curPage--;
            that.updateDom();
        });
    };
    this.nextPage = function () {
        var that = this;
        $(nextDom).on('click', function () {
            if (that.curPage >= that.endPage) return false;
            that.curPage++;
            that.updateDom();
        });
    };
    this.updateDom = function () {
        var str = '';
        startNum = this.curPage - 2 > 0 ? this.curPage - 2 : 1;
        endNum = this.curPage + 2 > this.endPage ? this.endPage : this.curPage + 2;

        if (startNum == 1 && this.endPage > 5) {
            endNum = 5;
        }

        if (this.curPage == this.endPage) {
            startNum = this.endPage - 3;
        }
        for (var i = startNum; i <= endNum; i++) {
            if (i == this.curPage) {
                str += '<li class="active" data-flag="' + i + '">' + i + '</li>';
            } else {
                str += '<li data-flag="' + i + '">' + i + '</li>';
            }

        }

        if (startNum == 1) {
            if (this.curPage == 1) {
                $(prevDom).hide();
            } else {
                $(prevDom).show();
            }
            $(boxDom).html(str + this.moreDom + this.endDom);
        } else if (startNum > 1 && this.curPage < 5) {
            $(prevDom).show();
            $(boxDom).html(this.firstDom + str + this.moreDom + this.endDom);
        } else if (this.curPage >= 5 && this.curPage < this.endPage - 3) {
            $(nextDom).show();
            $(boxDom).html(this.firstDom + this.moreDom + str + this.moreDom +
                this.endDom);
        } else if (this.curPage < this.endPage) {
            $(nextDom).show();
            $(boxDom).html(this.firstDom + this.moreDom + str);
        } else if (this.curPage == this.endPage) {
            $(nextDom).hide();
            $(boxDom).html(this.firstDom + this.moreDom + str);
        } else {
            $(boxDom).html(str + this.moreDom + this.endDom);
        }
        this.changePage();
    };
}

var lsPage = new PageObj('.ls_detail_num', '.prev_page_ls', '.next_page_ls');
lsPage.init();
var ggPage = new PageObj('.gg_detail_num', '.prev_page_gg', '.next_page_gg');
ggPage.init();
//下载文件
window.downloadFile = function (sUrl) {

    //iOS devices do not support downloading. We have to inform user about this.
    if (/(iP)/g.test(navigator.userAgent)) {
        alert(
            'Your device does not support files downloading. Please try again in desktop browser.'
        );
        return false;
    }

    //If in Chrome or Safari - download via virtual link click
    if (window.downloadFile.isChrome || window.downloadFile.isSafari) {
        //Creating new link node.
        var link = document.createElement('a');
        link.href = sUrl;

        if (link.download !== undefined) {
            //Set HTML5 download attribute. This will prevent file from opening if supported.
            var fileName = sUrl.substring(sUrl.lastIndexOf('/') + 1, sUrl.length);
            link.download = fileName;
        }

        //Dispatching click event.
        if (document.createEvent) {
            var e = document.createEvent('MouseEvents');
            e.initEvent('click', true, true);
            link.dispatchEvent(e);
            return true;
        }
    }

    // Force file download (whether supported by server).
    if (sUrl.indexOf('?') === -1) {
        sUrl += '?download';
    }

    window.open(sUrl, '_self');
    return true;
}
window.downloadFile.isChrome = navigator.userAgent.toLowerCase().indexOf('chrome') > -1;
window.downloadFile.isSafari = navigator.userAgent.toLowerCase().indexOf('safari') > -1;
$('.down_pdf').on('click', function () {
    downloadFile('http://h5.yscase.com/51fund/寰俊瀹氭姇1.28淇敼.pdf');
})
TRS.Page({
    elementId: 'js_page',	//分页输出ID选择器
    pageData: '#js_data',	//数据输出选择器
    pageType: 'WCM',		//分页类型
    ajaxData: insertItem,//异步请求
    ajaxType: 'get',		//请求类型
    ajaxDataType: 'xml',	//数据类型
    dataUrl: 'announce/data_2723.xml'//数据URL
});
TRS.Page({
    elementId: 'js_page1',	//分页输出ID选择器
    pageData: '#js_data1',	//数据输出选择器
    pageType: 'WCM',		//分页类型
    ajaxData: insertItem,//异步请求
    ajaxType: 'get',		//请求类型
    ajaxDataType: 'xml',	//数据类型
    dataUrl: 'lawfile/data_2723.xml'//数据URL
});
